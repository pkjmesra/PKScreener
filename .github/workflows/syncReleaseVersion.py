"""
    The MIT License (MIT)

    Copyright (c) 2023 pkjmesra

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

"""
"""
Keeps README.md and pkscreener/release.md on ONE release version with correct download links.

Replaces whatever version the links currently carry (never "the previous release", which drifts
when a run failed or a file was edited by hand), so it is idempotent. After syncing it verifies
that every ``releases/download/<version>/<asset>`` link has the new version and names an asset
that the build matrix really produces (uncommented ``FILE_NAME`` in w1-workflow-build-matrix.yml).

    python3 .github/workflows/syncReleaseVersion.py --version 0.46.20261225.957          # sync + verify
    python3 .github/workflows/syncReleaseVersion.py --check                              # verify only
    python3 .github/workflows/syncReleaseVersion.py --version V --assets-from-release   # also ask GitHub
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FILES = ("README.md", os.path.join("pkscreener", "release.md"))
WORKFLOW = os.path.join(".github", "workflows", "w1-workflow-build-matrix.yml")
VERSION_RE = r"\d+\.\d+\.\d{8}\.\d+"
DOWNLOAD_RE = re.compile(r"(releases/download/)([^/\s)\]]+)/([^\s)\]\"'<>]+)")
TAG_RE = re.compile(r"(releases/tag/)([^/\s)\]\"'<>]+)")
HEADING_RE = re.compile(rf"\[v{VERSION_RE}\]")


def builtAssets(workflowText):
    """Asset names the build matrix uploads: ``FILE_NAME`` on lines that are not commented out."""
    return sorted(set(re.findall(r"^\s*FILE_NAME:\s*(\S+)\s*$", workflowText, flags=re.MULTILINE)))


def syncText(text, version, isReleaseNotes=False):
    """The text with every download/tag link on ``version`` (and, in release.md, the heading)."""
    text = DOWNLOAD_RE.sub(lambda m: f"{m.group(1)}{version}/{m.group(3)}", text)
    text = TAG_RE.sub(lambda m: f"{m.group(1)}{version}", text)
    if isReleaseNotes:
        text = HEADING_RE.sub(f"[v{version}]", text, count=1)
    return text


def problems(text, version, assets, name="", isReleaseNotes=False):
    """Human-readable defects: wrong version, link to an asset the build does not produce, no links."""
    found = []
    links = DOWNLOAD_RE.findall(text)
    if not links:
        found.append(f"{name}: no releases/download/ links found")
    for _, linkVersion, asset in links:
        if linkVersion != version:
            found.append(f"{name}: {asset} links to version {linkVersion}, expected {version}")
        if asset not in assets:
            found.append(f"{name}: link to '{asset}', which the build does not produce (built: {', '.join(assets)})")
    if isReleaseNotes:
        heading = HEADING_RE.search(text)
        if heading is None or heading.group(0) != f"[v{version}]":
            found.append(f"{name}: heading is {heading.group(0) if heading else 'missing'}, expected [v{version}]")
    return found


def releaseAssets(version, repo="pkjmesra/PKScreener"):
    """Asset names GitHub lists for the release (needs the gh CLI and a token); None when unavailable."""
    try:
        out = subprocess.run(["gh", "release", "view", version, "-R", repo, "--json", "assets"],
                             capture_output=True, text=True, timeout=60, check=True).stdout
        return sorted(a["name"] for a in json.loads(out)["assets"])
    except Exception as e:
        print(f"Could not read release {version}: {e}")
        return None


def readVersionFromInit():
    with open(os.path.join(ROOT, "pkscreener", "classes", "__init__.py"), encoding="utf-8") as f:
        return re.search(rf"^VERSION = '({VERSION_RE})'", f.read(), flags=re.MULTILINE).group(1)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", help="Release version to write into README.md and release.md")
    parser.add_argument("--check", action="store_true", help="Only verify (version defaults to VERSION in __init__.py)")
    parser.add_argument("--assets-from-release", action="store_true", help="Also require the links' assets to exist on the GitHub release")
    args = parser.parse_args(argv)
    version = args.version or readVersionFromInit()
    with open(os.path.join(ROOT, WORKFLOW), encoding="utf-8") as f:
        assets = builtAssets(f.read())
    failures = []
    for rel in FILES:
        path = os.path.join(ROOT, rel)
        notes = rel.endswith("release.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if not args.check:
            updated = syncText(text, version, notes)
            if updated != text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(updated)
                print(f"Updated {rel} to {version}")
            text = updated
        failures += problems(text, version, assets, rel, notes)
    if args.assets_from_release:
        published = releaseAssets(version)
        if published is not None:
            failures += [f"release {version} has no asset '{a}'" for a in assets if a not in published]
    for line in failures:
        print(f"ERROR: {line}")
    if not failures:
        print(f"README.md and release.md are on {version}; links point to: {', '.join(assets)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
