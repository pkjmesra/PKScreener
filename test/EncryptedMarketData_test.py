"""Fast offline unit tests for alphanumeric OTPs, PDF data keys, and BaseDelta decryption."""
import pandas as pd

from PKDevTools.classes.Pikey import PKPikey
from PKDevTools.classes.PKDataCrypto import PKDataCrypto
from pkscreener.classes import OTPIssuer
from pkscreener.classes.AssetsManager import PKAssetsManager
from pkscreener.classes.PKUserRegistration import PKUserRegistration


def test_otp_issuer_accepts_alphanumeric_and_legacy_numeric():
    assert OTPIssuer._ok(PKDataCrypto.generateOTP(16)) is True
    assert OTPIssuer._ok(PKDataCrypto.generateOTP(12)) is True
    assert OTPIssuer._ok("123456") is True
    assert OTPIssuer._ok("0") is False
    assert OTPIssuer._ok("") is False
    assert OTPIssuer._ok("bad-token!") is False


def test_decrypt_day_payloads_paid_vs_trial():
    dates = pd.to_datetime(["2026-12-29", "2026-12-30"])
    full = {"TCS": pd.DataFrame({"Close": [4100.0, 4150.0]}, index=dates)}
    base_dict, delta_dict, latest = PKDataCrypto.splitBaseAndDelta(full)
    base_key, paid_key = PKDataCrypto.generateDEK(), PKDataCrypto.generateDEK()
    base_blob = PKDataCrypto.encryptPickle(base_dict, base_key, aad=f"{latest}:base".encode())
    delta_blob = PKDataCrypto.encryptPickle(delta_dict, paid_key, aad=f"{latest}:delta".encode())

    # Free/Trial user: only Base (< T) even if delta_blob is present
    trial_data = PKAssetsManager._decrypt_day_payloads(base_blob, delta_blob, latest, base_key, None, is_trial=True)
    assert list(trial_data["TCS"].index.strftime("%Y-%m-%d")) == ["2026-12-29"]

    # Paid user: Base  Delta (full T-1  T)
    paid_data = PKAssetsManager._decrypt_day_payloads(base_blob, delta_blob, latest, base_key, paid_key, is_trial=False)
    pd.testing.assert_frame_equal(paid_data["TCS"], full["TCS"])


def test_user_registration_data_keys_respect_paid_plan(tmp_path, monkeypatch):
    monkeypatch.setattr("PKDevTools.classes.Archiver.get_user_data_dir", lambda: str(tmp_path))
    otp = PKDataCrypto.generateOTP(16)
    base_k, paid_k = PKDataCrypto.generateDEK(), PKDataCrypto.generateDEK()
    assert PKPikey.createFile("555", otp, "555", baseDataKey=base_k, paidDataKey=paid_k)

    reg = PKUserRegistration()
    reg._baseDataKey, reg._paidDataKey = PKPikey.readDataKeys("555", otp)
    reg.trialMode = False
    reg.plan = {"m": 2000, "v": "2099-01-01"}
    assert PKUserRegistration.getDataKeys() == (base_k, paid_k)

    # Even if a paid key existed, Free/Trial plan never exposes it
    reg.plan = {"m": 0, "v": "2099-01-01"}
    assert PKUserRegistration.getDataKeys() == (base_k, None)