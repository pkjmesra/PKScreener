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
import sys
import os
from pkscreener.classes.MenuOptions import menu, menus
from pkscreener.classes.PKDemoHandler import PKDemoHandler
from pkscreener.classes.PKUserRegistration import PKUserRegistration, ValidationResult
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.Environment import PKEnvironment
from PKDevTools.classes.UserSubscriptions import PKUserSusbscriptions, PKSubscriptionModel
from pkscreener.classes import FreeScanOfTheDay
from pkscreener.classes.ScanEntitlements import isBasicScan


class PKPremiumHandler:

    @classmethod
    def _printFreeScansOfTheDay(cls):
        regular, piped = FreeScanOfTheDay.todays()
        OutputControls().printOutput(
            f"\n[+] {colorText.WARN}Trial / Limited Mode only permits basic scans (X:0, X:1) "
            f"and today's Free Scans of the Day:{colorText.END}\n"
            f"    • {colorText.GREEN}{regular}{colorText.END} - {FreeScanOfTheDay.label(regular)}\n"
            f"    • {colorText.GREEN}{piped}{colorText.END} - {FreeScanOfTheDay.label(piped)}\n"
        )
    @classmethod
    def _previousTradingDateStr(cls):
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        latest = PKDateUtilities.tradingDate()
        prev = PKDateUtilities.previousTradingDate(latest) if hasattr(PKDateUtilities, "previousTradingDate") else None
        latest_str = latest.strftime("%d %b %Y") if hasattr(latest, "strftime") else str(latest)
        prev_str = prev.strftime("%d %b %Y") if hasattr(prev, "strftime") else "the previous trading session"
        return prev_str, latest_str

    @classmethod
    def showFreePlanWelcomeNotice(cls, pause: bool = True):
        """Display Free/Unpaid plan limits (allowed scans of the day + T-1 data cutoff) at launch."""
        regular, piped = FreeScanOfTheDay.todays()
        prev_date_str, latest_date_str = cls._previousTradingDateStr()
        OutputControls().printOutput(
            f"\n{colorText.WARN}========================================================================{colorText.END}\n"
            f"{colorText.WARN}  FREE / UNPAID PLAN NOTICE{colorText.END}\n"
            f"{colorText.WARN}========================================================================{colorText.END}\n"
            f"  [+] Under the Free plan, you can run Basic Scans (X:0, X:1) and today's\n"
            f"      Allowed Free Scans of the Day:\n"
            f"        • {colorText.GREEN}{regular.replace('_', ':')}{colorText.END} — {FreeScanOfTheDay.label(regular)}\n"
            f"        • {colorText.GREEN}{piped.replace('_', ':')}{colorText.END} — {FreeScanOfTheDay.label(piped)}\n\n"
            f"  [+] {colorText.FAIL}Data Cutoff:{colorText.END} Free plan scan results are shown ONLY up to the\n"
            f"      previous trading session ({colorText.GREEN}{prev_date_str}{colorText.END}).\n"
            f"  [+] Today's ({colorText.WARN}{latest_date_str}{colorText.END}) scan results and intraday data are\n"
            f"      available exclusively for {colorText.GREEN}Premium / Paid{colorText.END} subscribers.\n"
            f"{colorText.WARN}========================================================================{colorText.END}\n"
        )
        if pause:
            try:
                OutputControls().takeUserInput(f"{colorText.GREEN}  [+] Press <Enter> to continue to the menu...{colorText.END}")
            except (EOFError, Exception):
                pass

    @classmethod
    def hasPremium(cls, mnu: menu, scanId: str = None):
        if mnu is None:
            return False
        if PKUserRegistration.isTrustedRunner():
            return True
        if not mnu.isPremium:
            return True

        # Paid subscriber (not in explicit trialMode) with a verified OTP session
        if (
            PKUserRegistration.sessionValidated()
            and not PKUserRegistration.isTrialMode()
            and PKUserRegistration.hasPaidPlan()
            and PKUserRegistration.revalidateSessionIfStale()
        ):
            return True

        # Trial / Limited Mode (or free-plan user): must be OTP-validated and match a free scan
        if PKUserRegistration.isTrialMode():
            if not PKUserRegistration.sessionValidated():
                res = PKUserRegistration.login()
                if res not in (ValidationResult.Success, ValidationResult.Trial) or not PKUserRegistration.sessionValidated():
                    return False
            if scanId and (isBasicScan(scanId) or FreeScanOfTheDay.isFreeScan(scanId)):
                return True
            cls._printFreeScansOfTheDay()
            return cls.showPremiumDemoOptions(mnu) == ValidationResult.Success

        return cls.showPremiumDemoOptions(mnu) == ValidationResult.Success

    @classmethod
    def showPremiumDemoOptions(cls, mnu):
        from pkscreener.classes import ConsoleUtility
        result, reason = PKUserRegistration.validateToken()
        ConsoleUtility.PKConsoleTools.clearScreen(forceTop=True)
        if (
            result
            and reason == ValidationResult.Success
            and not PKUserRegistration.isTrialMode()
            and PKUserRegistration.hasPaidPlan()
        ):
            return reason
        elif not result and reason == ValidationResult.BadOTP:
            return PKUserRegistration.login(trialCount=1)
        else:
            is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
            if not is_subscription_enabled and not PKUserRegistration.isTrialMode():
                return PKUserRegistration.login()
            if PKUserRegistration.isTrialMode():
                cls._printFreeScansOfTheDay()
            OutputControls().printOutput(f"[+] {colorText.GREEN}{mnu.menuText}{colorText.END}\n[+] {colorText.WARN}This is a premium/paid feature.{colorText.END}\n[+] {colorText.WARN}You do not seem to have a paid subscription to PKScreener or you are not logged-in. Please login!!{colorText.END}\n[+] {colorText.GREEN}If you would like to subscribe, please pay UPI: PKScreener@APL{colorText.END}\n[+] {colorText.GREEN}Or, Use GitHub sponsor link to sponsor: https://github.com/sponsors/pkjmesra?frequency=recurring&sponsor=pkjmesra{colorText.END}\n[+] {colorText.WARN}Or, Drop a message to {colorText.END}{colorText.GREEN}@ItsOnlyPK{colorText.END}{colorText.WARN} on telegram{colorText.END}\n[+] {colorText.WARN}Follow instructions in the response message to{colorText.END} {colorText.GREEN}/OTP on @nse_pkscreener_bot on telegram{colorText.END} {colorText.WARN}for subscription details!{colorText.END}")
            m = menus()
            m.renderUserDemoMenu()
            userDemoOption = OutputControls().takeUserInput(colorText.FAIL + "  [+] Select option: ") or "1"
            if str(userDemoOption).upper() in ["1"]:
                PKDemoHandler.demoForMenu(mnu)
                input("\n\nPress any key to exit ...")
            elif str(userDemoOption).upper() in ["3"]:
                PKUserRegistration.clearSession()
                PKUserRegistration.resetSavedUserCreds()
                return PKUserRegistration.login()
            elif str(userDemoOption).upper() in ["2"]:
                # Show instructions to subscribe
                subscriptionModelNames = f"\n\n[+] {colorText.GREEN}Following basic and premium subscription models are available. {colorText.END}\n[+] {colorText.GREEN}Premium subscription allows for unlimited premium scans:{colorText.END}\n"
                for name,value in PKUserSusbscriptions().subscriptionKeyValuePairs.items():
                    if name == PKSubscriptionModel.No_Subscription.name:
                        subscriptionModelNames = f"{subscriptionModelNames}\n[+]{colorText.WARN} {name} : ₹ {value} (Only Basic Scans are free){colorText.END}\n"
                    else:
                        subscriptionModelNames = f"{subscriptionModelNames}\n[+]{colorText.GREEN} {name.ljust(15)} : ₹ {value}{colorText.END}\n"
                subscriptionModelNames = f"{subscriptionModelNames}\n[+] {colorText.WARN}Please pay to subscribe:{colorText.END}\n[+] {colorText.GREEN}1. Using UPI(India) to {colorText.END}{colorText.FAIL}PKScreener@APL{colorText.END} or\n[+] {colorText.GREEN}2. Proudly sponsor: https://github.com/sponsors/pkjmesra?frequency=recurring&sponsor=pkjmesra\n{colorText.END}[+] {colorText.WARN}Please drop a message to @ItsOnlyPK on Telegram after paying to enable subscription!{colorText.END}\n\n"
                OutputControls().printOutput(subscriptionModelNames)
                input("\n\nPress any key to exit and pay...")
            sys.exit(0)
        return False
