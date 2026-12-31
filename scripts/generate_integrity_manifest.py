"""Build-time generator & Ed25519 signer for actions-data-download/integrity_manifest.json.

Usage:
  1. Per matrix runner (right after PyInstaller builds):
     python3 scripts/generate_integrity_manifest.py --emit-partial partial.json \
       --platform linux_x64 --onefile dist/pkscreenercli_x64.bin \
       --onedir dist_onedir/pkscreenercli/pkscreenercli

  2. Merge & sign in publish job:
     python3 scripts/generate_integrity_manifest.py --merge-partials partials/*.json \
       --output integrity_manifest.json --enforce warn --keep-last 5
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import glob
import importlib.metadata
import json
from pathlib import Path
import sys
from typing import Any

import requests

from pkscreener.classes.IntegrityCheck import (
    CORE_PACKAGES,
    MANIFEST_URL,
    canonical_payload_bytes,
    hash_frozen_binary,
    hash_package_tree,
)


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign_manifest(manifest: dict[str, Any]) -> str:
    from PKDevTools.classes import PlanClaim
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    priv_b64 = PlanClaim.signingKey()
    if not priv_b64:
        raise RuntimeError("PK_PLAN_SIGNING_KEY is not set; cannot sign integrity_manifest.json")
    sig = Ed25519PrivateKey.from_private_bytes(_b64d(priv_b64)).sign(
        canonical_payload_bytes(manifest)
    )
    return _b64e(sig)


def _prepend_unique(existing: list[str], new_vals: list[str], keep_last: int) -> list[str]:
    merged: list[str] = []
    for v in list(new_vals) + list(existing):
        if v and v not in merged:
            merged.append(v)
    return merged[:keep_last]


def emit_partial(output: str, platform_key: str, onefile: str | None, onedir: str | None) -> int:
    packages: dict[str, str] = {}
    versions: dict[str, str] = {}
    for pkg in CORE_PACKAGES:
        digest = hash_package_tree(pkg)
        if digest:
            packages[pkg] = digest
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except Exception:
            pass

    binaries: dict[str, str] = {}
    if onefile and Path(onefile).is_file():
        binaries[f"{platform_key}_onefile"] = hash_frozen_binary(Path(onefile), is_onedir=False)
    if onedir and Path(onedir).is_file():
        binaries[f"{platform_key}_onedir"] = hash_frozen_binary(Path(onedir), is_onedir=True)

    partial = {
        "platform": platform_key,
        "packages": packages,
        "versions": versions,
        "binaries": binaries,
    }
    Path(output).write_text(json.dumps(partial, indent=2, sort_keys=True), encoding="utf-8")
    print(f"✅ Wrote partial integrity data to {output}: {len(packages)} pkgs, {len(binaries)} binaries")
    return 0


def merge_and_sign(
    partial_patterns: list[str],
    output: str,
    enforce: str,
    keep_last: int,
    seed_url: str,
    min_app_version: str = "",
) -> int:
    # Seed rolling window from previous manifest so recently released builds remain valid
    prev: dict[str, Any] = {}
    try:
        r = requests.get(seed_url, timeout=15)
        if r.status_code == 200:
            prev = r.json() if isinstance(r.json(), dict) else {}
    except Exception:
        prev = {}

    packages_map: dict[str, list[str]] = {
        k: list(v) for k, v in (prev.get("packages") or {}).items() if isinstance(v, list)
    }
    binaries_map: dict[str, list[str]] = {
        k: list(v) for k, v in (prev.get("binaries") or {}).items() if isinstance(v, list)
    }
    min_versions: dict[str, str] = dict(prev.get("min_versions") or {})

    paths: list[str] = []
    for pat in partial_patterns:
        paths.extend(glob.glob(pat))
    if not paths:
        print("❌ No partial integrity files found.", file=sys.stderr)
        return 1

    for p in sorted(set(paths)):
        part = json.loads(Path(p).read_text(encoding="utf-8"))
        for pkg, sha in (part.get("packages") or {}).items():
            packages_map[pkg] = _prepend_unique(packages_map.get(pkg, []), [sha], keep_last)
        for bkey, sha in (part.get("binaries") or {}).items():
            binaries_map[bkey] = _prepend_unique(binaries_map.get(bkey, []), [sha], keep_last)
        for pkg, ver in (part.get("versions") or {}).items():
            if pkg in ("PKDevTools", "PKNSETools") and ver:
                min_versions[pkg] = ver

    manifest: dict[str, Any] = {
        "version": 1,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "enforce": enforce,
        "min_app_version": min_app_version or str(prev.get("min_app_version") or ""),
        "min_versions": min_versions,
        "packages": packages_map,
        "binaries": binaries_map,
    }
    manifest["signature"] = _sign_manifest(manifest)

    Path(output).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    print(f"✅ Signed and wrote {output} (enforce={enforce}, pkgs={list(packages_map)}, bins={list(binaries_map)})")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--emit-partial", help="Write partial JSON for one build runner")
    parser.add_argument("--platform", help="Platform key e.g. linux_x64, linux_arm64, windows_x64, darwin_arm64")
    parser.add_argument("--onefile", help="Path to built onefile binary")
    parser.add_argument("--onedir", help="Path to built onedir executable")
    parser.add_argument("--merge-partials", nargs="+", help="Glob(s) of partial JSON files to merge & sign")
    parser.add_argument("--output", default="integrity_manifest.json", help="Signed manifest output path")
    parser.add_argument("--enforce", default="warn", choices=["warn", "downgrade", "upgrade", "block"])
    parser.add_argument("--min-app-version", default="", help="Minimum required PKScreener VERSION")
    parser.add_argument("--keep-last", type=int, default=5, help="Rolling window of valid hashes per item")
    parser.add_argument("--seed-url", default=MANIFEST_URL)
    args = parser.parse_args(argv)

    if args.emit_partial:
        if not args.platform:
            parser.error("--platform is required with --emit-partial")
        return emit_partial(args.emit_partial, args.platform, args.onefile, args.onedir)
    if args.merge_partials:
        return merge_and_sign(args.merge_partials, args.output, args.enforce, args.keep_last, args.seed_url, min_app_version=args.min_app_version)
    parser.error("Provide either --emit-partial or --merge-partials")
    return 1


if __name__ == "__main__":
    sys.exit(main())
