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
# This version must never be changed in full other than the first two components
# if at all required. The last two components of the version are assigned by the
# CI/CD pipeline. Only, ever update major.minor. Don't update other parts ever.
# The pipeline will invoke updateVersion.py which will update the versions as
# required for the package as well as this file, ReadMe.txt file as well as
# commit the changes into the main/checked-out branch.
# major.minor.dateOfRelease.pipelineJobNumber
VERSION = '0.46.20270101.1000'

# Expose refactored modules for clean imports
from pkscreener.classes.MenuNavigation import MenuNavigator
from pkscreener.classes.DataLoader import StockDataLoader
from pkscreener.classes.NotificationService import NotificationService
from pkscreener.classes.BacktestUtils import BacktestResultsHandler, get_backtest_report_filename
from pkscreener.classes.ResultsLabeler import ResultsLabeler

__all__ = [
    'VERSION',
    # Menu handling
    'MenuNavigator',
    # Data loading
    'StockDataLoader',
    # Notifications
    'NotificationService',
    # Backtesting
    'BacktestResultsHandler',
    'get_backtest_report_filename',
    # Results
    'ResultsLabeler',
]
