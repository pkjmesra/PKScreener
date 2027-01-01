"""Historical intraday: the dated encrypted file is decrypted in memory with that day's key."""
import pickle
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from PKDevTools.classes.PKDataCrypto import PKDataCrypto
from pkscreener.classes.AssetsManager import PKAssetsManager

DAY = "2026-12-30"
DMY = "30122026"


def _intraday_blob(key, day=DAY):
    idx = pd.date_range(f"{day} 09:15", periods=3, freq="1min", tz="Asia/Kolkata")
    data = {"TCS": pd.DataFrame({"open": [1, 2, 3], "high": [2, 3, 4], "low": [1, 1, 2],
                                 "close": [2, 3, 4], "volume": [10, 20, 30]}, index=idx)}
    return PKDataCrypto.encryptBytes(pickle.dumps(data), key, aad=f"{day}:intraday:minute".encode())


@pytest.fixture(autouse=True)
def reset():
    PKAssetsManager.analysisDate = None
    PKAssetsManager._encrypted_data_cache.clear()
    PKAssetsManager._encrypted_manifest_cache = None
    yield
    PKAssetsManager.analysisDate = None
    PKAssetsManager._encrypted_data_cache.clear()
    PKAssetsManager._encrypted_manifest_cache = None


def _manifest_response():
    r = MagicMock(status_code=200)
    r.json.return_value = {"latest_date": "2026-12-31", "target_date_dmy": "31122026",
                           "base_file": "b.enc", "delta_file": "d.enc"}
    return r


def _run(paid_key_for_day, blob, manifest_status=200):
    fetched = []

    def fake_fetch(name, forceRedownload=False):
        fetched.append(name)
        return blob if name == f"intraday_stock_data_{DMY}.pkl.enc" else b""

    def fake_resolve(key_date=None):
        return ("base", "latest-paid" if key_date is None else paid_key_for_day, False)

    PKAssetsManager.analysisDate = DAY
    manifest = _manifest_response() if manifest_status == 200 else MagicMock(status_code=manifest_status)
    with patch("pkscreener.classes.AssetsManager.requests.get", return_value=manifest), \
         patch.object(PKAssetsManager, "_resolve_session_data_keys", side_effect=fake_resolve), \
         patch.object(PKAssetsManager, "_fetch_encrypted_blob", side_effect=fake_fetch):
        out = PKAssetsManager._load_encrypted_market_data({}, isIntraday=True)
    return out, fetched


def test_only_the_requested_days_file_is_fetched_and_decrypted_with_that_days_key():
    key = PKDataCrypto.generateDEK()
    (stock_dict, loaded), fetched = _run(key, _intraday_blob(key))
    assert loaded is True and "TCS" in stock_dict
    assert fetched == [f"intraday_stock_data_{DMY}.pkl.enc"]  # never the latest/generic file


def test_wrong_day_key_fails_instead_of_returning_other_data():
    blob = _intraday_blob(PKDataCrypto.generateDEK())
    (stock_dict, loaded), fetched = _run(PKDataCrypto.generateDEK(), blob)
    assert loaded is False and stock_dict == {}
    assert set(fetched) == {f"intraday_stock_data_{DMY}.pkl.enc"}  # retried once with a forced refresh


def test_missing_file_for_that_day_is_not_substituted():
    key = PKDataCrypto.generateDEK()
    (stock_dict, loaded), fetched = _run(key, b"")
    assert loaded is False and stock_dict == {}
    assert all(name.endswith(f"{DMY}.pkl.enc") for name in fetched)


def test_historical_day_loads_even_when_the_manifest_is_missing():
    """Regression: a 404 data_manifest.json must not block a past day's dated file."""
    key = PKDataCrypto.generateDEK()
    (stock_dict, loaded), fetched = _run(key, _intraday_blob(key), manifest_status=404)
    assert loaded is True and "TCS" in stock_dict
    assert fetched == [f"intraday_stock_data_{DMY}.pkl.enc"]


def test_failure_reason_distinguishes_missing_file_from_wrong_key():
    key = PKDataCrypto.generateDEK()
    _run(key, b"", manifest_status=404)
    assert "not found" in PKAssetsManager._encrypted_failure_reason
    _run(PKDataCrypto.generateDEK(), _intraday_blob(key), manifest_status=404)
    assert "could not be decrypted" in PKAssetsManager._encrypted_failure_reason
    _run(key, _intraday_blob(key), manifest_status=404)
    assert PKAssetsManager._encrypted_failure_reason is None


@pytest.fixture
def plan_ring():
    """Install a plan-file key ring on the real PKUserRegistration singleton and restore it afterwards."""
    from pkscreener.classes.PKUserRegistration import PKUserRegistration
    reg = PKUserRegistration()
    saved = getattr(reg, "_paidKeyring", {})

    def install(ring, paid="latest-paid"):
        reg._paidKeyring = dict(ring)
        return patch.multiple(
            PKUserRegistration,
            isTrustedRunner=MagicMock(return_value=False),
            getDataKeys=MagicMock(return_value=("base", paid)),
            getPaidKeyForDate=MagicMock(side_effect=lambda d: ring.get(d)),
            isTrialMode=MagicMock(return_value=False),
        )

    yield install
    reg._paidKeyring = saved


def test_ring_day_key_is_used_and_a_missing_day_is_never_replaced_by_the_latest_key(plan_ring):
    with patch.object(PKAssetsManager, "_fetch_datakeys_turso_http", return_value=(None, None)), \
            plan_ring({DAY: "day-key"}):
        assert PKAssetsManager._resolve_session_data_keys(key_date=DAY)[1] == "day-key"
        # a day that is not in a non-empty ring has no key: the latest key must NOT stand in for it
        assert PKAssetsManager._resolve_session_data_keys(key_date="2026-01-02")[1] is None


def test_legacy_plan_file_without_a_ring_still_falls_back_to_the_latest_key(plan_ring):
    with patch.object(PKAssetsManager, "_fetch_datakeys_turso_http", return_value=(None, None)), \
            plan_ring({}):
        assert PKAssetsManager._resolve_session_data_keys(key_date=DAY)[1] == "latest-paid"


def test_day_outside_the_plan_ring_reports_a_clear_reason():
    key = PKDataCrypto.generateDEK()

    def fake_resolve(key_date=None):
        return ("base", "latest-paid" if key_date is None else None, False)

    PKAssetsManager.analysisDate = DAY
    with patch("pkscreener.classes.AssetsManager.requests.get", return_value=MagicMock(status_code=404)), \
         patch.object(PKAssetsManager, "_resolve_session_data_keys", side_effect=fake_resolve), \
         patch.object(PKAssetsManager, "_fetch_encrypted_blob", return_value=_intraday_blob(key)):
        _, loaded = PKAssetsManager._load_encrypted_market_data({}, isIntraday=True)
    assert loaded is False
    assert "no key for 2026-12-30" in PKAssetsManager._encrypted_failure_reason
    assert "/otp" in PKAssetsManager._encrypted_failure_reason


def test_issuer_keyring_reaches_ninety_days():
    from pkscreener.classes import OTPIssuer
    assert OTPIssuer.KEYRING_DAYS == 90
    db = MagicMock()
    db.getRecentPaidKeys.return_value = {"2027-01-01": "p"}
    with patch.object(OTPIssuer.meta, "is_paid_model", return_value=True):
        assert OTPIssuer.data_keyring_for_model(600, db_manager=db) == {"2027-01-01": "p"}
    db.getRecentPaidKeys.assert_called_once_with(90)


def test_turso_key_lookup_makes_no_network_call_when_sqlite_is_primary(monkeypatch):
    """PK_DB_PROVIDER=sqlite: the direct Turso HTTP key read must not contact Turso at all."""
    monkeypatch.setenv("PK_DB_PROVIDER", "sqlite")
    monkeypatch.setenv("TDU", "libsql://example.turso.io")
    monkeypatch.setenv("TAT", "tok")
    with patch("pkscreener.classes.AssetsManager.requests.post") as post:
        assert PKAssetsManager._fetch_datakeys_turso_http(key_date=DAY) == (None, None)
    post.assert_not_called()


def test_turso_key_lookup_still_works_when_turso_is_primary(monkeypatch):
    monkeypatch.delenv("PK_DB_PROVIDER", raising=False)
    monkeypatch.setenv("TDU", "libsql://example.turso.io")
    monkeypatch.setenv("TAT", "tok")
    resp = MagicMock(status_code=200)
    resp.json.return_value = {"results": [{"response": {"result": {"rows": [[{"value": "b"}, {"value": "p"}]]}}}]}
    with patch("pkscreener.classes.AssetsManager.requests.post", return_value=resp) as post:
        assert PKAssetsManager._fetch_datakeys_turso_http(key_date=DAY) == ("b", "p")
    assert post.call_args.kwargs["json"]["requests"][0]["stmt"]["args"][0]["value"] == DAY
