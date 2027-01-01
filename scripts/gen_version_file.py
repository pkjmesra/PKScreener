"""Write the Windows version-resource file for ``pyinstaller --version-file``.

    python scripts/gen_version_file.py 0.46.20261226.965 version_info.txt

The exe then shows a product name, company and version in Explorer -> Properties -> Details. This does *not*
by itself change what SmartScreen/Defender decide (only code signing and reputation do) but unnamed binaries
look more suspicious to users and to some antivirus heuristics.

Windows stores each of the four numeric version fields in 16 bits, while our versions look like
``0.46.20261226.965`` (a YYYYMMDD date), so an oversized field is reduced to its last four digits (MMDD).
The full, untouched version string is still shown as ``FileVersion``/``ProductVersion``.
"""
import re
import sys

NAME = "PKScreener"
DESCRIPTION = "PKScreener - open-source NSE stock screener"
COMPANY = "PKScreener"
COPYRIGHT = "Copyright (c) 2023 pkjmesra. MIT License"


def numeric_version(version):
    parts = [int(p) for p in re.findall(r"\d+", str(version))][:4]
    parts += [0] * (4 - len(parts))
    return tuple(p if p <= 65535 else int(str(p)[-4:]) for p in parts)


def render(version, filename="pkscreenercli.exe"):
    v = numeric_version(version)
    s = str(version)
    return f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v!r},
    prodvers={v!r},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', {COMPANY!r}),
        StringStruct('FileDescription', {DESCRIPTION!r}),
        StringStruct('FileVersion', {s!r}),
        StringStruct('InternalName', {NAME!r}),
        StringStruct('LegalCopyright', {COPYRIGHT!r}),
        StringStruct('OriginalFilename', {filename!r}),
        StringStruct('ProductName', {NAME!r}),
        StringStruct('ProductVersion', {s!r})
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


if __name__ == "__main__":
    text = render(sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0")
    if len(sys.argv) > 2:   # write the file ourselves: PowerShell redirection would add a BOM / UTF-16
        with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
