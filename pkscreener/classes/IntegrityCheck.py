"""Runtime & build-time SHA-256 integrity verification for PKScreener and its core libraries.

Works across:
  - Source / pip installs (.py): deterministic SHA-256 tree hash of PKDevTools, PKNSETools, PKBrokers
  - PyInstaller --onefile builds: SHA-256 of sys.executable (covers the entire bundled PYZ)
  - PyInstaller --onedir builds: combined SHA-256 of sys.executable + base_library.zip
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import sys
import time
from typing import Any, Optional

import requests
from PKDevTools.classes import Archiver
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes.log import default_logger


MANIFEST_URL = (
    "https://raw.githubusercontent.com/pkjmesra/PKScreener/"
    "actions-data-download/actions-data-download/integrity_manifest.json"
)
MANIFEST_CACHE_TTL_SECONDS = 3600
CORE_PACKAGES: tuple[str, ...] = ("PKDevTools", "PKNSETools", "PKBrokers")
REQUIRED_PACKAGES: tuple[str, ...] = ("PKDevTools", "PKNSETools")


@dataclass(frozen=True)
class IntegrityResult:
    ok: bool
    mode: str  # "source" | "onefile" | "onedir" | "skipped"
    enforce: str  # "warn" | "downgrade" | "block"
    mismatches: tuple[str, ...] = ()
    error: Optional[str] = None


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def canonical_payload_bytes(manifest: dict[str, Any]) -> bytes:
    body = {k: v for k, v in manifest.items() if k != "signature"}
    return json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")


def verify_manifest_signature(manifest: dict[str, Any]) -> bool:
    """Verify Ed25519 signature using the baked-in PlanClaim public key."""
    try:
        from PKDevTools.classes import PlanClaim
        pub_b64 = PlanClaim.publicKey()
        if not pub_b64:
            return True
        sig_b64 = str(manifest.get("signature") or "").strip()
        if not sig_b64:
            return False
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(_b64d(pub_b64)).verify(
            _b64d(sig_b64), canonical_payload_bytes(manifest)
        )
        return True
    except Exception as exc:
        default_logger().warning(f"Integrity manifest signature check failed: {exc}")
        return False


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_package_tree(package_name: str) -> Optional[str]:
    """Compute deterministic SHA-256 over all .py files of an installed package (source/pip mode)."""
    try:
        mod = importlib.import_module(package_name)
    except ImportError:
        return None
    mod_file = getattr(mod, "__file__", None)
    if not mod_file:
        return None
    pkg_root = Path(mod_file).resolve().parent
    if not pkg_root.is_dir():
        return None
    py_files = sorted(
        p for p in pkg_root.rglob("*.py")
        if "__pycache__" not in p.parts
    )
    if not py_files:
        return None
    h = hashlib.sha256()
    for p in py_files:
        rel = p.relative_to(pkg_root).as_posix().encode("utf-8")
        # Normalize CRLF -> LF so Windows/Linux/macOS produce identical hashes
        raw = p.read_bytes().replace(b"\r\n", b"\n")
        h.update(rel + b"\0" + hashlib.sha256(raw).digest() + b"\n")
    return h.hexdigest()


def hash_frozen_binary(exe_path: Path, is_onedir: bool = False) -> str:
    """Compute SHA-256 for a PyInstaller --onefile or --onedir build."""
    exe = Path(exe_path).resolve()
    if not is_onedir:
        return _sha256_file(exe)
    h = hashlib.sha256()
    h.update(b"exe\0" + _sha256_file(exe).encode("ascii") + b"\n")
    for rel in ("_internal/base_library.zip", "base_library.zip"):
        candidate = exe.parent / rel
        if candidate.is_file():
            h.update(rel.encode("utf-8") + b"\0" + _sha256_file(candidate).encode("ascii") + b"\n")
            break
    return h.hexdigest()


def _detect_frozen_mode() -> str:
    """Return 'source', 'onefile', or 'onedir'."""
    if not getattr(sys, "frozen", False):
        return "source"
    exe_dir = Path(sys.executable).resolve().parent
    if (exe_dir / "_internal").is_dir() or (exe_dir / "base_library.zip").is_file():
        return "onedir"
    return "onefile"


def _platform_key() -> str:
    sys_name = platform.system().lower()
    machine = platform.machine().lower()
    arch = "arm64" if ("arm" in machine or "aarch64" in machine) else "x64"
    return f"{sys_name}_{arch}"


def _version_tuple(ver: str) -> tuple[int, ...]:
    parts = []
    for tok in str(ver).split("."):
        digits = "".join(ch for ch in tok if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def _installed_version(pkg: str) -> Optional[str]:
    try:
        return importlib.metadata.version(pkg)
    except Exception:
        return None


def _fetch_manifest(timeout: float = 5.0) -> Optional[dict[str, Any]]:
    cache_path = Path(Archiver.get_user_data_dir()) / "integrity_manifest_cache.json"
    try:
        if cache_path.is_file() and (time.time() - cache_path.stat().st_mtime) < MANIFEST_CACHE_TTL_SECONDS:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and verify_manifest_signature(cached):
                return cached
    except Exception:
        pass

    try:
        resp = requests.get(
            MANIFEST_URL,
            headers={"Cache-Control": "no-cache"},
            timeout=timeout,
        )
        if resp.status_code != 200 or not resp.text:
            return None
        manifest = resp.json()
        if not isinstance(manifest, dict) or not verify_manifest_signature(manifest):
            return None
        try:
            cache_path.write_text(json.dumps(manifest), encoding="utf-8")
        except OSError:
            pass
        return manifest
    except Exception as exc:
        default_logger().debug(f"Could not fetch integrity manifest: {exc}")
        return None


def verify_runtime_integrity(manifest: Optional[dict[str, Any]] = None) -> IntegrityResult:
    """Verify installed libraries (source/pip) or binary digest (onefile/onedir) against signed manifest."""
    mode = _detect_frozen_mode()
    if manifest is None:
        manifest = _fetch_manifest()
    if not manifest:
        return IntegrityResult(ok=True, mode="skipped", enforce="warn", error="manifest_unavailable")

    enforce = str(manifest.get("enforce") or "warn").strip().lower()
    mismatches: list[str] = []
    # 0. Check minimum required PKScreener app version
    min_app_ver = str(manifest.get("min_app_version") or "").strip()
    if min_app_ver:
        from pkscreener.classes import VERSION as APP_VERSION
        if _version_tuple(APP_VERSION) < _version_tuple(min_app_ver):
            mismatches.append(f"PKScreener version {APP_VERSION} < required {min_app_ver}")
    # 1. Check minimum package versions when metadata is available
    for pkg, min_ver in (manifest.get("min_versions") or {}).items():
        cur_ver = _installed_version(pkg)
        if cur_ver and _version_tuple(cur_ver) < _version_tuple(min_ver):
            mismatches.append(f"{pkg} version {cur_ver} < required {min_ver}")

    # 2. Mode-specific SHA-256 verification
    if mode == "source":
        allowed_pkgs = manifest.get("packages") or {}
        for pkg in CORE_PACKAGES:
            expected = set(allowed_pkgs.get(pkg) or [])
            if not expected:
                continue
            actual = hash_package_tree(pkg)
            if actual is None:
                if pkg in REQUIRED_PACKAGES:
                    mismatches.append(f"{pkg} not found")
                continue
            if actual not in expected:
                mismatches.append(f"{pkg} SHA mismatch ({actual[:12]}...)")
    else:
        pkey = f"{_platform_key()}_{mode}"
        allowed_bins = set((manifest.get("binaries") or {}).get(pkey) or [])
        if allowed_bins:
            actual = hash_frozen_binary(Path(sys.executable), is_onedir=(mode == "onedir"))
            if actual not in allowed_bins:
                mismatches.append(f"{pkey} binary SHA mismatch ({actual[:12]}...)")

    return IntegrityResult(
        ok=(len(mismatches) == 0),
        mode=mode,
        enforce=enforce,
        mismatches=tuple(mismatches),
    )

def _run_forced_upgrade(mode: str, mismatches: tuple[str, ...], min_app_ver: str = "") -> None:
    """Enforce upgrade for both frozen binaries (OTAUpdater) and source/pip installs."""
    reason = "; ".join(mismatches)
    if mode in ("onefile", "onedir"):
        from pkscreener.classes.OtaUpdater import OTAUpdater
        OTAUpdater.forceUpdate(required_version=min_app_ver, reason=reason)
        sys.exit(1)

    # Source / pip install
    import subprocess
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "pkdevtools", "pknsetools", "pkscreener"]
    OutputControls().printOutput(
        f"{colorText.WARN}[+] Mandatory upgrade required ({reason}).{colorText.END}\n"
        f"{colorText.GREEN}[+] Running: {' '.join(cmd)}{colorText.END}\n"
    )
    try:
        OutputControls().takeUserInput(
            f"{colorText.GREEN}  [+] Press <Enter> to upgrade now (or Ctrl+C to exit): {colorText.END}"
        )
        subprocess.check_call(cmd)
        OutputControls().printOutput(
            f"{colorText.GREEN}[+] Upgrade complete! Please re-launch PKScreener.{colorText.END}\n"
        )
    except (KeyboardInterrupt, Exception) as exc:
        OutputControls().printOutput(f"{colorText.FAIL}[!] Upgrade did not complete: {exc}{colorText.END}\n")
    sys.exit(1)

def verify_at_launch(args=None) -> IntegrityResult:
    """Launch hook for pkscreenercli.py — skipped for trusted CI runners, bot, and testbuild."""
    from pkscreener.classes.PKUserRegistration import PKUserRegistration

    if PKUserRegistration.isTrustedRunner():
        return IntegrityResult(ok=True, mode="skipped", enforce="warn")
    if args is not None and (getattr(args, "testbuild", False) or getattr(args, "bot", False) or getattr(args, "telegram", False)):
        return IntegrityResult(ok=True, mode="skipped", enforce="warn")

    manifest = _fetch_manifest()
    result = verify_runtime_integrity(manifest=manifest)
    if result.ok or result.mode == "skipped":
        return result

    details = "; ".join(result.mismatches)
    default_logger().warning(f"Integrity verification failed ({result.mode}): {details}")
    OutputControls().printOutput(
        f"\n{colorText.FAIL}[!] Library / binary integrity check failed ({result.mode}):{colorText.END}\n"
        f"{colorText.WARN}    {details}{colorText.END}\n"
        f"{colorText.GREEN}[+] Please update PKScreener and its libraries (pip install -U pkdevtools pknsetools pkscreener) "
        f"or download the latest official release.{colorText.END}\n"
    )
    if result.enforce == "upgrade":
        _run_forced_upgrade(
            result.mode,
            result.mismatches,
            min_app_ver=str((manifest or {}).get("min_app_version") or ""),
        )
    if result.enforce == "block":
        sys.exit(1)
    if result.enforce == "downgrade":
        PKUserRegistration.downgradeToFreePlan("Outdated or modified library/binary")
    return result
