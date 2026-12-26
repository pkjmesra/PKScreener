"""Print the PyInstaller ``--splash`` argument when the build machine can make a native splash, else nothing.

    pyinstaller --onefile $(python scripts/pyi_splash_args.py) ... pkscreener/pkscreenercli.py

PyInstaller's splash needs Tcl/Tk in the build Python and does not exist on macOS (the console banner of
``pkscreener/splash.py`` covers macOS and every terminal). Skipping it silently keeps a machine without Tk
able to build the binary.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE = os.path.join(ROOT, "screenshots", "splash.png")


def splash_arg(platform=None, has_tk=None, image=IMAGE):
    platform = platform or sys.platform
    if platform == "darwin" or not os.path.isfile(image):
        return ""
    if has_tk is None:
        try:
            import tkinter  # noqa: F401
            has_tk = True
        except Exception:
            has_tk = False
    return f"--splash={os.path.relpath(image)}" if has_tk else ""


if __name__ == "__main__":
    print(splash_arg())
