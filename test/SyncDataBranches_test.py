"""Offline tests (real git, throwaway repos) for scripts/sync_main_into_data_branch.sh
and the w21 workflow that runs it."""
import os
import shutil
import subprocess
import textwrap

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "sync_main_into_data_branch.sh")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "w21-workflow-sync-data-branches.yml")

pytestmark = pytest.mark.skipif(shutil.which("git") is None or shutil.which("bash") is None,
                                reason="git/bash required")

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")


def git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, env=ENV, capture_output=True, text=True)
    if check and r.returncode:
        raise AssertionError(f"git {args} failed: {r.stdout}{r.stderr}")
    return r.stdout.strip()


def write(repo, rel, text):
    p = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def commit(repo, msg):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)


@pytest.fixture
def repos(tmp_path):
    """origin (bare) + a work clone. main and two data branches with diverged history."""
    origin = str(tmp_path / "origin.git")
    work = str(tmp_path / "work")
    subprocess.run(["git", "init", "-q", "--bare", origin], env=ENV, check=True)
    subprocess.run(["git", "--git-dir", origin, "symbolic-ref", "HEAD", "refs/heads/main"], env=ENV, check=True)
    subprocess.run(["git", "clone", "-q", origin, work], env=ENV, check=True, capture_output=True)
    git(work, "checkout", "-q", "-b", "main")
    write(work, "pkscreener/app.py", "v1\n")
    write(work, "pkscreener/gone.py", "old\n")
    write(work, ".github/workflows/w.yml", "a: 1\n")
    write(work, "results/Indices/list.csv", "main-list-v1\n")
    write(work, "results/Data/defaults.json", "{}\n")
    commit(work, "init")
    git(work, "push", "-q", "origin", "main")
    for b in ("SubData", "actions-data-download"):
        git(work, "checkout", "-q", "-b", b, "main")
        # the branch's own data, edited independently of main
        write(work, "results/Data/otp_metadata.json", f'{{"branch":"{b}"}}\n')
        write(work, "results/Indices/list.csv", f"{b}-own-list\n")
        write(work, "actions-data-download/stock_data_base_31122026.pkl.enc", f"enc-{b}\n")
        commit(work, f"{b} data")
        git(work, "push", "-q", "origin", b)
        git(work, "checkout", "-q", "main")
    return origin, work


def run_sync(repo, branch, extra_env=None):
    env = dict(ENV, **(extra_env or {}))
    return subprocess.run(["bash", SCRIPT, branch, "origin/main", "origin"], cwd=repo, env=env,
                          capture_output=True, text=True)


def main_commit(work, files, deletes=()):
    git(work, "checkout", "-q", "main")
    for rel, text in files.items():
        write(work, rel, text)
    for rel in deletes:
        os.remove(os.path.join(work, rel))
    commit(work, "main change")
    git(work, "push", "-q", "origin", "main")
    git(work, "fetch", "-q", "origin")


def show(work, branch, rel):
    r = subprocess.run(["git", "show", f"origin/{branch}:{rel}"], cwd=work, env=ENV,
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


@pytest.mark.parametrize("branch", ["SubData", "actions-data-download"])
def test_source_changes_flow_and_protected_paths_are_kept(repos, branch):
    _, work = repos
    main_commit(
        work,
        {"pkscreener/app.py": "v2\n", "pkscreener/new.py": "new\n",
         ".github/workflows/w.yml": "a: 2\n",
         "results/Indices/list.csv": "main-list-v2\n",      # main edits a protected file
         "results/Data/defaults.json": '{"x":1}\n'},
        deletes=["pkscreener/gone.py"],
    )
    git(work, "checkout", "-q", branch)
    git(work, "reset", "-q", "--hard", f"origin/{branch}")
    r = run_sync(work, branch)
    assert r.returncode == 0, r.stdout + r.stderr
    # source: main wins
    assert show(work, branch, "pkscreener/app.py") == "v2\n"
    assert show(work, branch, "pkscreener/new.py") == "new\n"
    assert show(work, branch, ".github/workflows/w.yml") == "a: 2\n"
    assert show(work, branch, "pkscreener/gone.py") is None
    # protected: the branch's own copy survives, even where main changed the same file
    assert show(work, branch, "results/Indices/list.csv") == f"{branch}-own-list\n"
    assert show(work, branch, "results/Data/otp_metadata.json") == f'{{"branch":"{branch}"}}\n'
    assert show(work, branch, "actions-data-download/stock_data_base_31122026.pkl.enc") == f"enc-{branch}\n"


def test_main_deleting_protected_files_does_not_delete_them_from_the_branch(repos):
    _, work = repos
    main_commit(work, {"pkscreener/app.py": "v2\n"},
                deletes=["results/Indices/list.csv", "results/Data/defaults.json"])
    git(work, "checkout", "-q", "SubData")
    git(work, "reset", "-q", "--hard", "origin/SubData")
    assert run_sync(work, "SubData").returncode == 0
    assert show(work, "SubData", "results/Indices/list.csv") == "SubData-own-list\n"
    assert show(work, "SubData", "results/Data/defaults.json") == "{}\n"
    assert show(work, "SubData", "pkscreener/app.py") == "v2\n"


def test_files_main_adds_under_protected_paths_are_kept(repos):
    _, work = repos
    main_commit(work, {"results/Indices/brand_new.csv": "n\n"})
    git(work, "checkout", "-q", "SubData")
    git(work, "reset", "-q", "--hard", "origin/SubData")
    assert run_sync(work, "SubData").returncode == 0
    assert show(work, "SubData", "results/Indices/brand_new.csv") == "n\n"


def test_source_modify_delete_conflict_is_resolved_in_favour_of_main(repos):
    _, work = repos
    # the branch edits a source file; main deletes it
    git(work, "checkout", "-q", "SubData")
    write(work, "pkscreener/gone.py", "edited on branch\n")
    commit(work, "branch edits source")
    git(work, "push", "-q", "origin", "SubData")
    main_commit(work, {"pkscreener/app.py": "v2\n"}, deletes=["pkscreener/gone.py"])
    git(work, "checkout", "-q", "SubData")
    git(work, "reset", "-q", "--hard", "origin/SubData")
    r = run_sync(work, "SubData")
    assert r.returncode == 0, r.stdout + r.stderr
    assert show(work, "SubData", "pkscreener/gone.py") is None


def test_already_up_to_date_makes_no_commit(repos):
    _, work = repos
    main_commit(work, {"pkscreener/app.py": "v2\n"})
    git(work, "checkout", "-q", "SubData")
    git(work, "reset", "-q", "--hard", "origin/SubData")
    assert run_sync(work, "SubData").returncode == 0
    tip = git(work, "rev-parse", "origin/SubData")
    git(work, "fetch", "-q", "origin")
    r = run_sync(work, "SubData")
    assert r.returncode == 0 and "nothing to do" in r.stdout
    git(work, "fetch", "-q", "origin")
    assert git(work, "rev-parse", "origin/SubData") == tip


def test_a_rejected_push_is_retried_on_a_fresh_merge(repos, tmp_path):
    origin, work = repos
    main_commit(work, {"pkscreener/app.py": "v2\n"})
    # remote hook rejects the first push only (simulates a concurrent writer)
    flag = str(tmp_path / "rejected-once")
    hook = os.path.join(origin, "hooks", "pre-receive")
    with open(hook, "w") as f:
        f.write(textwrap.dedent(f"""\
            #!/bin/sh
            if [ ! -f "{flag}" ]; then touch "{flag}"; echo "simulated race" >&2; exit 1; fi
            exit 0
            """))
    os.chmod(hook, 0o755)
    git(work, "checkout", "-q", "SubData")
    git(work, "reset", "-q", "--hard", "origin/SubData")
    r = run_sync(work, "SubData")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "retry 1/" in r.stdout
    git(work, "fetch", "-q", "origin")
    assert show(work, "SubData", "pkscreener/app.py") == "v2\n"
    assert show(work, "SubData", "results/Indices/list.csv") == "SubData-own-list\n"


def test_workflow_is_wired_for_every_main_push_and_both_branches():
    doc = yaml.safe_load(open(WORKFLOW))
    on = doc.get("on") or doc.get(True)
    assert on["push"]["branches"] == ["main"]
    assert "workflow_dispatch" in on
    job = doc["jobs"]["sync"]
    assert set(job["strategy"]["matrix"]["branch"]) == {"SubData", "actions-data-download"}
    assert job["strategy"]["fail-fast"] is False
    assert doc["concurrency"]["cancel-in-progress"] is False
    text = open(WORKFLOW).read()
    assert "sync_main_into_data_branch.sh" in text
    assert "secrets.CI_PAT" in text            # workflow-file pushes need a PAT
    assert os.path.exists(SCRIPT)


def test_every_kind_of_source_conflict_resolves_to_main(repos):
    """Same-line edit, and a file added independently on both sides: main wins."""
    _, work = repos
    git(work, "checkout", "-q", "actions-data-download")
    write(work, "pkscreener/app.py", "branch edit of the same line\n")
    write(work, "pkscreener/both_added.py", "branch version\n")
    commit(work, "branch diverges on source")
    git(work, "push", "-q", "origin", "actions-data-download")
    main_commit(work, {"pkscreener/app.py": "main edit of the same line\n",
                       "pkscreener/both_added.py": "main version\n"})
    git(work, "checkout", "-q", "actions-data-download")
    git(work, "reset", "-q", "--hard", "origin/actions-data-download")
    r = run_sync(work, "actions-data-download")
    assert r.returncode == 0, r.stdout + r.stderr
    assert show(work, "actions-data-download", "pkscreener/app.py") == "main edit of the same line\n"
    assert show(work, "actions-data-download", "pkscreener/both_added.py") == "main version\n"
    assert show(work, "actions-data-download",
                "actions-data-download/stock_data_base_31122026.pkl.enc") == "enc-actions-data-download\n"


def test_works_in_a_checkout_with_a_narrow_fetch_refspec(repos, tmp_path):
    """Regression: actions/checkout only maps the target branch, so origin/main did
    not exist, the merge silently failed and an unchanged branch was 'pushed'."""
    origin, work = repos
    main_commit(work, {"pkscreener/app.py": "v2\n"})
    ci = str(tmp_path / "ci")
    subprocess.run(["git", "clone", "-q", "--single-branch", "--branch", "SubData", origin, ci],
                   env=ENV, check=True, capture_output=True)
    assert subprocess.run(["git", "rev-parse", "-q", "--verify", "origin/main"], cwd=ci, env=ENV,
                          capture_output=True).returncode != 0          # really absent
    r = run_sync(ci, "SubData")
    assert r.returncode == 0, r.stdout + r.stderr
    git(work, "fetch", "-q", "origin")
    assert show(work, "SubData", "pkscreener/app.py") == "v2\n"
    assert show(work, "SubData", "results/Indices/list.csv") == "SubData-own-list\n"
    # and the merge really is a merge of main
    assert git(work, "merge-base", "--is-ancestor", "origin/main", "origin/SubData", check=False) == ""
    assert subprocess.run(["git", "merge-base", "--is-ancestor", "origin/main", "origin/SubData"],
                          cwd=work, env=ENV).returncode == 0


def test_an_unresolvable_main_ref_fails_instead_of_pushing_nothing(repos):
    _, work = repos
    git(work, "checkout", "-q", "SubData")
    git(work, "reset", "-q", "--hard", "origin/SubData")
    r = subprocess.run(["bash", SCRIPT, "SubData", "origin/no-such-branch", "origin"], cwd=work,
                       env=ENV, capture_output=True, text=True)
    assert r.returncode != 0 and "pushed" not in r.stdout


def test_unrelated_histories_and_file_directory_clashes_never_error(repos):
    """No merge error in any shape: a path that is a file on one side and a directory on the other,
    in source and in a protected folder, and a branch that shares no history with main."""
    origin, work = repos
    # branch: 'pkscreener/clash' is a FILE, results/Data/pair is a FILE
    git(work, "checkout", "-q", "SubData")
    write(work, "pkscreener/clash", "file on branch\n")
    write(work, "results/Data/pair", "branch file\n")
    commit(work, "branch clashes")
    git(work, "push", "-q", "origin", "SubData")
    # main: 'pkscreener/clash' is a DIRECTORY, results/Data/pair/ is a directory
    main_commit(work, {"pkscreener/clash/inner.py": "dir on main\n", "results/Data/pair/x.csv": "main dir\n"})
    git(work, "checkout", "-q", "SubData")
    git(work, "reset", "-q", "--hard", "origin/SubData")
    r = run_sync(work, "SubData")
    assert r.returncode == 0, r.stdout + r.stderr
    assert show(work, "SubData", "pkscreener/clash/inner.py") == "dir on main\n"     # main wins
    assert show(work, "SubData", "results/Data/pair") == "branch file\n"             # branch keeps its own
    # a branch with a completely unrelated history
    git(work, "checkout", "-q", "--orphan", "Orphan")
    git(work, "rm", "-rq", "--cached", ".")
    for f in ("pkscreener", ".github", "results", "actions-data-download"):
        shutil.rmtree(os.path.join(work, f), ignore_errors=True)
    write(work, "results/Data/only_here.json", "{}\n")
    write(work, "stale_source.py", "old\n")
    commit(work, "unrelated root")
    git(work, "push", "-q", "origin", "Orphan")
    git(work, "reset", "-q", "--hard", "origin/Orphan")
    r = run_sync(work, "Orphan")
    assert r.returncode == 0, r.stdout + r.stderr
    git(work, "fetch", "-q", "origin")
    assert show(work, "Orphan", "results/Data/only_here.json") == "{}\n"
    assert show(work, "Orphan", "stale_source.py") is None                           # main is the source of truth
    assert show(work, "Orphan", "pkscreener/app.py") == "v1\n"


def test_branch_source_drift_is_reset_to_main_but_data_is_untouched(repos):
    _, work = repos
    git(work, "checkout", "-q", "actions-data-download")
    write(work, "pkscreener/app.py", "edited only on the branch\n")
    commit(work, "drift")
    git(work, "push", "-q", "origin", "actions-data-download")
    git(work, "reset", "-q", "--hard", "origin/actions-data-download")
    assert run_sync(work, "actions-data-download").returncode == 0     # main is unchanged since, yet drift is undone
    git(work, "fetch", "-q", "origin")
    assert show(work, "actions-data-download", "pkscreener/app.py") == "v1\n"
    assert show(work, "actions-data-download",
                "actions-data-download/stock_data_base_31122026.pkl.enc") == "enc-actions-data-download\n"
