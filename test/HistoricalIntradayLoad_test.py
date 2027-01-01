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


def _run(paid_key_for_day, blob):
    fetched = []

    def fake_fetch(name, forceRedownload=False):
        fetched.append(name)
        return blob if name == f"intraday_stock_data_{DMY}.pkl.enc" else b""

    def fake_resolve(key_date=None):
        return ("base", "latest-paid" if key_date is None else paid_key_for_day, False)

    PKAssetsManager.analysisDate = DAY
    with patch("pkscreener.classes.AssetsManager.requests.get", return_value=_manifest_response()), \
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
