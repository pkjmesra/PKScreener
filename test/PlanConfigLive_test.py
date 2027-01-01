"""Owner plan-config helpers: every price the bot shows comes from the live planconfig (offline)."""
import pytest

import pkscreener.classes.AlertSubscriptions as A


@pytest.fixture(autouse=True)
def _reset_cache():
    A._planConfigCache.update({"at": 0.0, "cfg": {}})
    yield
    A._planConfigCache.update({"at": 0.0, "cfg": {}})


def test_table_defaults_and_overrides():
    rows = {k: (p, d, o) for k, p, d, o in A.planConfigTable({})}
    assert rows["DAILY"] == (31, 1, False) and rows["ALL_1W"] == (600, 7, False)
    cfg = {"ALL_1W": {"price": 500.0, "validityDays": 10}, "PIPED": {"price": 45.0, "validityDays": None}}
    rows = {k: (p, d, o) for k, p, d, o in A.planConfigTable(cfg)}
    assert rows["ALL_1W"] == (500.0, 10, True) and rows["PIPED"] == (45.0, 1, True) and rows["ALL_1Y"][2] is False


def test_text_marks_overrides():
    text = A.planConfigText({"ALL_1M": {"price": 1800.0, "validityDays": None}})
    assert "ALL_1M" in text and "1800" in text and "*" in text


@pytest.mark.parametrize("text,expected", [
    ("600", (600.0, None)), ("600 7", (600.0, 7)), ("600,7", (600.0, 7)), ("- 10", (None, 10)),
    ("reset", ("RESET", None)), ("DEFAULT", ("RESET", None)), ("0", (0.0, None)),
])
def test_parse_plan_edit(text, expected):
    assert A.parsePlanEdit(text) == expected


@pytest.mark.parametrize("bad", ["", "abc", "-5", "100 0", "-"])
def test_parse_plan_edit_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        A.parsePlanEdit(bad)


def test_prices_follow_the_config_immediately_and_autorenew_text_too(monkeypatch):
    cfg = {"DAILY": {"price": 35.0, "validityDays": None}, "PIPED": {"price": 45.0, "validityDays": None},
           "ALL_1W": {"price": 500.0, "validityDays": None}}
    monkeypatch.setattr(A, "getDynamicPlanConfig", lambda force_refresh=False: cfg)
    assert A.priceForScan("X_12_1", A.DAILY) == 35
    assert A.priceForScan("P_1_1_12", A.DAILY) == 45
    assert A.priceForScan("ALL", A.ALL_1W) == 500
    assert A.priceForScan("ALL", A.ALL_1M) == 2000          # untouched plan keeps its default
    assert "₹ 35 / ₹ 45" in A.autoRenewText()
    labels = [row[0]["text"] for row in A.planButtons("X_12_1")]
    assert any("₹ 35" in t for t in labels) and any("₹ 500" in t for t in labels)
