"""README.md / release.md version + download-link sync. Pure text, no network."""
import importlib.util
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("syncReleaseVersion", os.path.join(ROOT, ".github", "workflows", "syncReleaseVersion.py"))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

ASSETS = ["pkscreenercli.exe", "pkscreenercli_x64.bin"]
BASE = "https://github.com/pkjmesra/PKScreener/releases/download"


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def test_built_assets_ignore_commented_matrix_entries():
    text = "  FILE_NAME: a.exe\n  #   FILE_NAME: mac.run\n      FILE_NAME: b.bin\n"
    assert S.builtAssets(text) == ["a.exe", "b.bin"]


def test_sync_replaces_any_old_version_not_just_the_last_release():
    text = f"[W]: {BASE}/0.46.20260615.927/pkscreenercli.exe\n[L]: {BASE}/9.9.20200101.1/pkscreenercli_x64.bin\nsee releases/tag/1.2.20200101.3\n"
    out = S.syncText(text, "0.46.20261225.957")
    assert out.count("0.46.20261225.957") == 3 and "20260615" not in out and "20200101" not in out
    assert S.syncText(out, "0.46.20261225.957") == out  # idempotent


def test_heading_updated_only_in_release_notes_and_only_the_latest():
    text = "1. [v0.46.20260615.927] release\n2. [v0.45.20250101.1] release\n"
    out = S.syncText(text, "0.46.20261225.957", isReleaseNotes=True)
    assert out.startswith("1. [v0.46.20261225.957]") and "[v0.45.20250101.1]" in out
    assert S.syncText(text, "0.46.20261225.957") == text  # README untouched


def test_problems_flag_wrong_version_and_unbuilt_asset():
    text = f"{BASE}/1.0.20200101.1/pkscreenercli.exe\n{BASE}/2.0.20200101.1/pkscreenercli_x64.run\n"
    found = S.problems(text, "2.0.20200101.1", ASSETS, "f")
    assert any("expected 2.0.20200101.1" in x for x in found)
    assert any("does not produce" in x for x in found)
    assert S.problems(f"{BASE}/2.0.20200101.1/pkscreenercli.exe", "2.0.20200101.1", ASSETS) == []
    assert S.problems("no links", "1.0.20200101.1", ASSETS)


def test_repository_docs_agree_and_link_only_built_assets():
    """The live README.md and release.md carry one version and only links to assets the workflow builds."""
    assets = S.builtAssets(_read(".github/workflows/w1-workflow-build-matrix.yml"))
    readme, notes = _read("README.md"), _read("pkscreener/release.md")
    versions = {m[1] for text in (readme, notes) for m in S.DOWNLOAD_RE.findall(text)}
    assert len(versions) == 1, f"README.md and release.md disagree: {versions}"
    version = versions.pop()
    assert re.fullmatch(S.VERSION_RE, version)
    assert S.problems(readme, version, assets, "README.md") == []
    assert S.problems(notes, version, assets, "release.md", isReleaseNotes=True) == []
