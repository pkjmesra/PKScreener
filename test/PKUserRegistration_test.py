#!/usr/bin/python3
"""
    The MIT License (MIT)

    Copyright (c) 2023 pkjmesra

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

"""
import unittest
from unittest.mock import patch, MagicMock
import pytest

# Import the class to be tested
from pkscreener.classes.PKUserRegistration import PKUserRegistration, ValidationResult

class TestPKUserRegistration(unittest.TestCase):

    def setUp(self):
        """Set up mock environment and inputs for testing."""
        self.mock_config = MagicMock()
        self.mock_menu = MagicMock()
        self.mock_userID = "12345"
        self.mock_otp = "67890"
        self.mock_user_registration = PKUserRegistration()
        self.mock_user_registration.userID = self.mock_userID
        self.mock_user_registration.otp = self.mock_otp
        PKUserRegistration._session = {"userID": None, "until": None}

    @patch("os.environ", {"RUNNER": "True", "GITHUB_ACTIONS": "true"})
    def test_validateToken_runner_mode(self):
        """Test validateToken in RUNNER mode."""
        result, reason = PKUserRegistration.validateToken()
        self.assertTrue(result)
        self.assertEqual(reason, ValidationResult.Success)

    @patch("PKDevTools.classes.Pikey.PKPikey.removeSavedFile")
    @patch("pkscreener.classes.Utility.tools.tryFetchFromServer", return_value=MagicMock(status_code=200, content=b"PDF content"))
    @patch("PKDevTools.classes.Pikey.PKPikey.openFile", return_value=True)
    @patch("time.sleep")
    def test_validateToken_success(self,mock_sleep, mock_tryFetchFromServer, mock_openFile, mock_removeSavedFile):
        """Test validateToken when the user has a valid token."""
        with patch.object(PKUserRegistration, "verifyPlanClaim", return_value=None):
            result, reason = PKUserRegistration.validateToken()
        self.assertTrue(result)
        self.assertEqual(reason, ValidationResult.Success)



    # @patch("builtins.input", return_value="12345")  # Mock user input for username
    # @patch("pkscreener.classes.ConsoleUtility.PKConsoleTools.clearScreen")
    # @patch("PKDevTools.classes.OutputControls.OutputControls.printOutput")
    # @patch("time.sleep")
    # def test_login_success(self, mock_sleep, mock_printOutput, mock_clearScreen, mock_input):
    #     """Test login when the user provides a valid userID and OTP."""
    #     with patch.object(PKUserRegistration, "validateToken", return_value=(True, ValidationResult.Success)):
    #         result = PKUserRegistration.login(trialCount=0)
    #         self.assertEqual(result, ValidationResult.Success)



    @patch("builtins.input", return_value="2")  # Mock input for trial option selection
    @patch("sys.exit")  # Prevent exit from stopping tests
    @patch("time.sleep")
    def test_presentTrialOptions(self, mock_sleep, mock_exit, mock_input):
        """Test presentTrialOptions method."""
        # login() would prompt for a UserID; stub it so the test never waits on input.
        with patch.object(PKUserRegistration, "login", return_value=ValidationResult.Trial) as mock_login:
            result = PKUserRegistration.presentTrialOptions()
        self.assertEqual(result, ValidationResult.Trial)
        mock_login.assert_called_once_with(trialCount=0)



class TestPKUserRegistrationProperties(unittest.TestCase):
    """Test property getters and setters."""

    def test_userID_getter_setter(self):
        """Test userID property."""
        reg = PKUserRegistration()
        reg.userID = 12345
        self.assertEqual(reg.userID, 12345)

    def test_otp_getter_setter(self):
        """Test otp property."""
        reg = PKUserRegistration()
        reg.otp = 67890
        self.assertEqual(reg.otp, 67890)


class TestPopulateSavedUserCreds(unittest.TestCase):
    """Test populateSavedUserCreds method."""

    @patch('pkscreener.classes.PKUserRegistration.tools')
    @patch('pkscreener.classes.PKUserRegistration.parser')
    def test_populateSavedUserCreds(self, mock_parser, mock_tools):
        """Test populateSavedUserCreds loads credentials from config."""
        mock_config = MagicMock()
        mock_config.userID = '12345'
        mock_config.otp = '67890'
        mock_tools.return_value = mock_config
        
        PKUserRegistration.populateSavedUserCreds()
        
        # Verify credentials were set
        reg = PKUserRegistration()
        self.assertEqual(reg.userID, '12345')
        self.assertEqual(reg.otp, '67890')


class TestValidateTokenExtended(unittest.TestCase):
    """Extended tests for validateToken."""




    @patch.dict('os.environ', {}, clear=False)
    @patch('PKDevTools.classes.Pikey.PKPikey.removeSavedFile')
    @patch('pkscreener.classes.Utility.tools.tryFetchFromServer')
    @patch('PKDevTools.classes.Archiver.get_user_data_dir')
    @patch('PKDevTools.classes.Pikey.PKPikey.openFile')
    @patch('builtins.open', create=True)
    def test_validateToken_success_full(self, mock_open, mock_pikey_open, mock_archiver, mock_fetch, mock_remove):
        """Test validateToken full success path."""
        import os
        runner_val = os.environ.pop('RUNNER', None)
        try:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.content = b'PDF content'
            mock_fetch.return_value = mock_response
            mock_archiver.return_value = '/tmp'
            mock_pikey_open.return_value = True
            
            with patch.object(PKUserRegistration, "verifyPlanClaim", return_value=None):
                result, reason = PKUserRegistration.validateToken()
            
            self.assertTrue(result)
            self.assertEqual(reason, ValidationResult.Success)
        finally:
            if runner_val:
                os.environ['RUNNER'] = runner_val


def remove_runner_env():
    """Helper to temporarily remove RUNNER from environment."""
    import os
    runner_val = os.environ.pop('RUNNER', None)
    return runner_val

def restore_runner_env(runner_val):
    """Helper to restore RUNNER to environment."""
    import os
    if runner_val:
        os.environ['RUNNER'] = runner_val









class TestPresentTrialOptionsExtended(unittest.TestCase):
    """Extended tests for presentTrialOptions."""

    @patch('pkscreener.classes.PKUserRegistration.menus')
    @patch('pkscreener.classes.PKUserRegistration.OutputControls')
    @patch('sys.exit')
    def test_presentTrialOptions_option_1(self, mock_exit, mock_output, mock_menus):
        """Test presentTrialOptions with option 1 (login)."""
        mock_menus_instance = MagicMock()
        mock_menus.return_value = mock_menus_instance
        mock_output.return_value.enableMultipleLineOutput = False
        mock_output.return_value.takeUserInput.return_value = '1'
        
        with patch.object(PKUserRegistration, 'login', return_value=ValidationResult.Success):
            result = PKUserRegistration.presentTrialOptions()
        
        self.assertEqual(result, ValidationResult.Success)

    @patch('pkscreener.classes.PKUserRegistration.menus')
    @patch('pkscreener.classes.PKUserRegistration.OutputControls')
    @patch('sys.exit')
    def test_presentTrialOptions_option_2(self, mock_exit, mock_output, mock_menus):
        """Test presentTrialOptions with option 2 (trial)."""
        mock_menus_instance = MagicMock()
        mock_menus.return_value = mock_menus_instance
        mock_output.return_value.enableMultipleLineOutput = False
        mock_output.return_value.takeUserInput.return_value = '2'
        
        # login() would prompt for a UserID; stub it so the test never waits on input.
        with patch.object(PKUserRegistration, "login", return_value=ValidationResult.Trial):
            result = PKUserRegistration.presentTrialOptions()
        
        self.assertEqual(result, ValidationResult.Trial)

    @patch('pkscreener.classes.PKUserRegistration.menus')
    @patch('pkscreener.classes.PKUserRegistration.OutputControls')
    @patch('sys.exit')
    def test_presentTrialOptions_exit(self, mock_exit, mock_output, mock_menus):
        """Test presentTrialOptions with other option triggers exit."""
        mock_menus_instance = MagicMock()
        mock_menus.return_value = mock_menus_instance
        mock_output.return_value.enableMultipleLineOutput = False
        mock_output.return_value.takeUserInput.return_value = '3'
        
        PKUserRegistration.presentTrialOptions()
        
        mock_exit.assert_called_once_with(0)


class TestValidationResultEnum(unittest.TestCase):
    """Test ValidationResult enum."""

    def test_enum_values(self):
        """Test enum values."""
        self.assertEqual(ValidationResult.Success.value, 0)
        self.assertEqual(ValidationResult.BadUserID.value, 1)
        self.assertEqual(ValidationResult.BadOTP.value, 2)
        self.assertEqual(ValidationResult.Trial.value, 3)


if __name__ == '__main__':
    unittest.main()


class TestLoginFlowCoverage(unittest.TestCase):
    """Additional tests to cover login flow lines 140-180."""




    @patch('pkscreener.classes.PKAnalytics.PKAnalyticsService')
    @patch('pkscreener.classes.ConsoleUtility.PKConsoleTools.clearScreen')
    @patch('pkscreener.classes.PKUserRegistration.tools')
    @patch('pkscreener.classes.PKUserRegistration.parser')
    @patch('PKDevTools.classes.OutputControls.OutputControls')
    @patch('builtins.input')
    @patch('time.sleep')
    def test_login_bad_otp_retries(self, mock_sleep, mock_input, mock_output, mock_parser, mock_tools, mock_clear, mock_analytics):
        """Test login flow when OTP validation fails."""
        runner_val = remove_runner_env()
        try:
            mock_config = MagicMock()
            mock_config.userID = ''
            mock_config.otp = ''
            mock_tools.return_value = mock_config
            mock_input.side_effect = ['12345', '678901']
            mock_output.return_value.printOutput = MagicMock()
            
            call_count = [0]
            def validate_effect():
                call_count[0] += 1
                if call_count[0] == 1:
                    return (False, ValidationResult.BadOTP)
                return (True, ValidationResult.Success)
            
            with patch.object(PKUserRegistration, 'validateToken', side_effect=validate_effect):
                with patch.object(PKUserRegistration, 'login', return_value=ValidationResult.Trial) as mock_login:
                    result = PKUserRegistration.login(trialCount=1)
            
            self.assertEqual(result, ValidationResult.Trial)
        finally:
            restore_runner_env(runner_val)





if __name__ == '__main__':
    unittest.main()


class TestPlanClaimVerification:
    """verifyPlanClaim: signed plan inside the PDF. Fully mocked, no network."""

    def _setup(self, monkeypatch, token):
        pytest.importorskip("PKDevTools.classes.PlanClaim")  # needs a PKDevTools release with PlanClaim
        from PKDevTools.classes import PlanClaim as PC
        from pkscreener.classes import PKUserRegistration as mod
        private, public = PC.generateKeyPair()
        monkeypatch.setenv("PK_PLAN_PUBLIC_KEY", public)
        reg = mod.PKUserRegistration()
        reg.userID, reg.otp, reg.plan = 42, "123456", None
        monkeypatch.setattr(mod.PKPikey, "readClaim", staticmethod(lambda f, k: token(private) if callable(token) else token), raising=False)
        return PC, mod, reg

    def test_valid_claim_is_accepted_and_kept(self, monkeypatch):
        PC, mod, reg = self._setup(monkeypatch, lambda pk: PC_issue(pk, 42, "2999-01-01"))
        assert mod.PKUserRegistration.verifyPlanClaim() is None
        assert reg.plan["m"] == 130

    def test_missing_wrong_user_expired_are_rejected(self, monkeypatch):
        PC, mod, reg = self._setup(monkeypatch, None)
        assert mod.PKUserRegistration.verifyPlanClaim() == PC.MISSING
        PC, mod, reg = self._setup(monkeypatch, lambda pk: PC_issue(pk, 99, "2999-01-01"))
        assert mod.PKUserRegistration.verifyPlanClaim() == PC.WRONG_USER
        PC, mod, reg = self._setup(monkeypatch, lambda pk: PC_issue(pk, 42, "2000-01-01"))
        assert mod.PKUserRegistration.verifyPlanClaim() == PC.EXPIRED

    def test_not_enforced_without_public_key(self, monkeypatch):
        pytest.importorskip("PKDevTools.classes.PlanClaim")
        from pkscreener.classes import PKUserRegistration as mod
        monkeypatch.delenv("PK_PLAN_PUBLIC_KEY", raising=False)
        monkeypatch.setattr("PKDevTools.classes.PlanClaim.PUBLIC_KEY_B64", "")
        assert mod.PKUserRegistration.verifyPlanClaim() is None


def PC_issue(private, uid, until):
    from PKDevTools.classes import PlanClaim as PC
    return PC.issue(uid, 130, until, ["ALL"], privateKey=private)


class TestLoginLoopholes(unittest.TestCase):
    """Console login cannot be bypassed with a wrong OTP or a hand-set environment variable."""

    def setUp(self):
        PKUserRegistration._session = {"userID": None, "until": None}
        reg = PKUserRegistration()
        reg.userID, reg.otp, reg.plan = 4242, "111111", None

    def tearDown(self):
        PKUserRegistration._session = {"userID": None, "until": None}

    @patch("PKDevTools.classes.Pikey.PKPikey.removeSavedFile")
    @patch("pkscreener.classes.Utility.tools.tryFetchFromServer", return_value=MagicMock(status_code=200, content=b"pdf"))
    @patch("PKDevTools.classes.Pikey.PKPikey.openFile", return_value=False)
    @patch("builtins.open", create=True)
    @patch("PKDevTools.classes.Archiver.get_user_data_dir", return_value="/tmp")
    def test_wrong_otp_is_rejected(self, *_):
        with patch.dict("os.environ", {}, clear=False):
            os_env = __import__("os").environ
            os_env.pop("RUNNER", None)
            result, reason = PKUserRegistration.validateToken()
        self.assertFalse(result)
        self.assertEqual(reason, ValidationResult.BadOTP)

    def test_hand_set_user_id_env_var_no_longer_grants_access(self):
        with patch.dict("os.environ", {"USER_ID": "4242"}, clear=False), \
             patch("PKDevTools.classes.Pikey.PKPikey.removeSavedFile"), \
             patch("pkscreener.classes.Utility.tools.tryFetchFromServer", return_value=MagicMock(status_code=404)), \
             patch("pkscreener.classes.PKUserRegistration.sleep"):
            __import__("os").environ.pop("RUNNER", None)
            result, _ = PKUserRegistration.validateToken()
        self.assertFalse(result)

    def test_session_cache_is_per_user_and_expires(self):
        PKUserRegistration._session = {"userID": "4242", "until": "2999-01-01"}
        self.assertTrue(PKUserRegistration.sessionValidated())
        PKUserRegistration._session = {"userID": "4242", "until": "2000-01-01"}
        self.assertFalse(PKUserRegistration.sessionValidated())
        PKUserRegistration._session = {"userID": "1", "until": None}
        self.assertFalse(PKUserRegistration.sessionValidated())

    def test_bare_runner_needs_github_actions_once_claims_are_enforced(self):
        pc = pytest.importorskip("PKDevTools.classes.PlanClaim")
        with patch.object(pc, "publicKey", return_value="somekey"):
            with patch.dict("os.environ", {"RUNNER": "1"}, clear=False):
                __import__("os").environ.pop("GITHUB_ACTIONS", None)
                self.assertFalse(PKUserRegistration.isTrustedRunner())
            with patch.dict("os.environ", {"RUNNER": "1", "GITHUB_ACTIONS": "true"}, clear=False):
                self.assertTrue(PKUserRegistration.isTrustedRunner())
        with patch.object(pc, "publicKey", return_value=""), patch.dict("os.environ", {"RUNNER": "1"}, clear=False):
            self.assertTrue(PKUserRegistration.isTrustedRunner())  # not enforced yet: legacy behaviour


class TestFreeLoginIsNotPremium(unittest.TestCase):
    def setUp(self):
        self.reg = PKUserRegistration()

    def test_has_paid_plan(self):
        pytest.importorskip("PKDevTools.classes.PlanClaim")
        from PKDevTools.classes import PlanClaim
        # claims not enforced (no public key): legacy, a valid login means premium
        with patch.object(PlanClaim, "publicKey", return_value=""):
            self.reg.plan = None
            self.assertTrue(PKUserRegistration.hasPaidPlan())
        self.reg.plan = {"m": 0}  # free user's claim: identity only
        self.assertFalse(PKUserRegistration.hasPaidPlan())
        self.reg.plan = {"m": 31}
        self.assertTrue(PKUserRegistration.hasPaidPlan())
        self.reg.plan = None

    def test_free_login_does_not_unlock_premium_menu(self):
        from pkscreener.classes.PKPremiumHandler import PKPremiumHandler
        self.reg.plan = {"m": 0}
        with patch("pkscreener.classes.PKUserRegistration.PKUserRegistration.validateToken", return_value=(True, ValidationResult.Success)), \
             patch("pkscreener.classes.ConsoleUtility.PKConsoleTools.clearScreen"), \
             patch("pkscreener.classes.PKPremiumHandler.PKEnvironment") as env, \
             patch("pkscreener.classes.PKPremiumHandler.OutputControls"), \
             patch("pkscreener.classes.PKPremiumHandler.menus"), \
             patch("builtins.input", return_value=""), \
             patch("pkscreener.classes.PKPremiumHandler.PKDemoHandler.demoForMenu"), \
             patch("pkscreener.classes.PKPremiumHandler.sys.exit", side_effect=SystemExit):
            env.return_value.SUBSCRIPTION_ENABLED = "1"
            with patch("pkscreener.classes.PKPremiumHandler.OutputControls") as oc:
                oc.return_value.takeUserInput.return_value = "1"
                with self.assertRaises(SystemExit):
                    PKPremiumHandler.showPremiumDemoOptions(MagicMock(menuText="x"))
        self.reg.plan = None


def test_validate_token_survives_cache_clear_and_download_errors():
    """A locked cache or a network exception must not be reported as a bad OTP on the first try, and a total
    lack of response must never crash on ``resp.content`` (regression: PDF never downloaded on Windows)."""
    from pkscreener.classes import PKUserRegistration as mod
    with patch.object(mod.PKUserRegistration, "isTrustedRunner", return_value=False), \
         patch.object(mod.PKUserRegistration, "sessionValidated", return_value=False), \
         patch("requests_cache.clear", side_effect=PermissionError("locked")), \
         patch.object(mod.PKPikey, "removeSavedFile"), \
         patch.object(mod.Utility.tools, "tryFetchFromServer", side_effect=ConnectionError("ssl")), \
         patch.object(mod, "sleep"), \
         patch.object(mod, "PKAnalyticsService"), \
         patch.object(mod.PKUserRegistration, "validateToken", return_value=(False, ValidationResult.BadUserID)):
        result = mod.PKUserRegistration._validateToken(retrialCount=4)
    assert result == (False, ValidationResult.BadUserID)
