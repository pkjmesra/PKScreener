"""Static, offline guards for how workflows publish market data and keep OTP PDFs in step with data keys.

Rules locked in here:
  * market data reaches the public branch only encrypted (*.pkl.enc / *.db.zip.enc): a workflow that can
    stage plaintext .pkl/.db must carry the PLAINTEXT GUARD before it commits;
  * nothing deletes past intraday files;
  * a changed data key refreshes every still-valid OTP PDF (same OTP) and the rebuilt PDF keeps its key ring.
"""
import ast
import os
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
STAGES_PLAINTEXT = re.compile(r"git add[^\n]*(\$pkl_file|\$db_file|\*\.pkl|\*\.db\b|results/Data/\s|results/Data/ )")
DELETE_VERB = re.compile(r"(\brm\s|git rm|rmtree|-delete|\.unlink\(|os\.remove|Remove-Item)")


def _code_lines(path):
    return [(n, l) for n, l in enumerate(path.read_text().splitlines(), 1) if not l.strip().startswith("#")]


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.name)
def test_every_workflow_parses(wf):
    yaml.safe_load(wf.read_text())


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.name)
def test_workflows_that_can_stage_plaintext_market_data_carry_the_guard_before_committing(wf):
    text = wf.read_text()
    if not STAGES_PLAINTEXT.search(text):
        pytest.skip("stages no .pkl/.db")
    assert "PLAINTEXT GUARD" in text, f"{wf.name} can `git add` a plaintext .pkl/.db without the guard"
    commit = re.search(r"git commit", text[text.index("PLAINTEXT GUARD"):])
    assert commit, f"{wf.name}: the guard must come BEFORE `git commit`"


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.name)
def test_no_workflow_deletes_past_intraday_or_candle_snapshot_data(wf):
    offenders = [f"{n}: {l.strip()}" for n, l in _code_lines(wf)
                 if DELETE_VERB.search(l) and re.search(r"intraday|candles/|candles_|1m_candles", l, re.I)]
    assert not offenders, f"{wf.name} deletes intraday/candle data:\n" + "\n".join(offenders)


def test_data_publisher_snapshot_cleanup_removes_nothing():
    text = (ROOT / ".github/workflows/w-data-publisher.yml").read_text()
    assert "shutil.rmtree" not in text


# ---- OTP PDFs must follow the data keys -------------------------------------------------------------
def test_sub_data_workflow_has_a_refreshkeys_subtype_that_runs_the_refresh():
    wf = yaml.safe_load((ROOT / ".github/workflows/w18-workflow-sub-data.yml").read_text())
    steps = [s for j in wf["jobs"].values() for s in j["steps"]]
    refresh = [s for s in steps if "--refreshkeys" in s.get("run", "")]
    assert len(refresh) == 1
    assert "refreshkeys" in refresh[0]["if"]
    assert "PK_PLAN_SIGNING_KEY" in refresh[0]["env"]          # the rebuilt PDF keeps its signed plan claim


def test_subworkflows_refreshes_kept_users_and_keeps_the_key_ring_on_every_rebuild():
    source = (ROOT / ".github/workflows/subworkflows.py").read_text()
    tree = ast.parse(source)
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    # the hourly update refreshes users whose PDF was merely KEPT (they never reach the issue branch)
    update_src = ast.get_source_segment(source, funcs["triggerSubscriptionsUpdate"])
    assert "refreshKeyringPDFs(" in update_src
    # a rebuild must carry the ring, otherwise historical intraday analysis silently stops working
    create_src = ast.get_source_segment(source, funcs["PKPikey_create"])
    assert "paidKeyring" in create_src
    assert update_src.count("expectedRing") >= 3               # checked for currency and passed on both rebuilds
    assert '"--refreshkeys"' in source and "args.refreshkeys" in source


def test_key_refresh_module_is_standalone_so_the_workflow_can_load_it_by_path():
    source = (ROOT / "pkscreener/classes/OTPKeyRefresh.py").read_text()
    imported = {n.names[0].name.split(".")[0] for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Import)}
    assert imported <= {"importlib", "os"}                      # stdlib only


def _calls_to_restore(path):
    """(charge keyword value or None) for every restoreStandingSubscriptions(...) call in a file."""
    tree = ast.parse(open(path).read())
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "restoreStandingSubscriptions":
            kw = {k.arg: getattr(k.value, "value", None) for k in node.keywords}
            found.append(kw.get("charge", True))      # the DB default is charge=True
    return found


def test_hourly_subscription_job_is_a_charging_backup_for_the_bot():
    """w18 runs every hour: it renews on trading days when the bot is down at the open. That is safe only
    because DBManager never charges on weekends/holidays (tested in PKDevTools) - so it must charge,
    and the bot must charge too."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    job = _calls_to_restore(os.path.join(root, ".github", "workflows", "subworkflows.py"))
    assert job and all(c is True for c in job), job
    bot = _calls_to_restore(os.path.join(root, "pkscreener", "pkscreenerbot.py"))
    assert bot == [True], bot
