"""The app must start on machines without a git executable (GitPython raises ImportError at import)."""
import subprocess
import sys


def test_importing_the_app_does_not_need_a_git_executable():
    code = (
        "import os, sys\n"
        "os.environ['PATH'] = ''\n"                      # no git anywhere
        "os.environ.pop('GIT_PYTHON_REFRESH', None)\n"
        "os.environ['GIT_PYTHON_GIT_EXECUTABLE'] = '/nonexistent/git'\n"
        "import pkscreener\n"
        "import git\n"                                   # would raise 'Bad git executable' without the setting
        "print('OK', os.environ['GIT_PYTHON_REFRESH'])\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-800:]
    assert "OK quiet" in out.stdout


def test_an_explicit_user_setting_wins():
    code = ("import os\nos.environ['GIT_PYTHON_REFRESH']='raise'\nimport pkscreener\n"
            "print(os.environ['GIT_PYTHON_REFRESH'])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.stdout.strip().endswith("raise")
