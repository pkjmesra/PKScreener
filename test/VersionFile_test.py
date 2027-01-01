import importlib.util
import os


def _mod():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "gen_version_file.py")
    spec = importlib.util.spec_from_file_location("gen_version_file", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_numeric_version_fits_16_bit_fields():
    m = _mod()
    assert m.numeric_version("0.46.20261226.965") == (0, 46, 1226, 965)
    assert m.numeric_version("1.2") == (1, 2, 0, 0)
    assert all(0 <= p <= 65535 for p in m.numeric_version("9.99999.123456789.7"))


def test_rendered_file_is_valid_pyinstaller_version_syntax():
    """PyInstaller eval()s this file with its own VSVersionInfo & co.; capture the calls with stand-ins."""
    m = _mod()
    seen = {}

    def rec(name):
        return lambda *a, **k: seen.setdefault(name, []).append((a, k)) or (name, a, k)

    env = {n: rec(n) for n in ("VSVersionInfo", "FixedFileInfo", "StringFileInfo", "StringTable", "StringStruct", "VarFileInfo", "VarStruct")}
    eval(m.render("0.46.20261226.965"), env)
    strings = dict(a for a, _ in seen["StringStruct"])
    assert strings["ProductName"] == "PKScreener" and strings["FileVersion"] == "0.46.20261226.965"
    assert seen["FixedFileInfo"][0][1]["filevers"] == (0, 46, 1226, 965)
