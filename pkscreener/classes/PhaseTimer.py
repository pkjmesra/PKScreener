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
import os
import time
from contextlib import contextmanager

from PKDevTools.classes.log import default_logger

_PROCESS_START = time.monotonic()

# Phase timing is silent unless this environment variable is set to any non-empty value.
ENABLE_ENV_VAR = "PKSCREENER_PHASE_TIMING"


@contextmanager
def phase_timer(name):
    """Log how long a named phase of a scan took.

    Silent by default. Set ``PKSCREENER_PHASE_TIMING=1`` to emit one DEBUG line per phase: ``PHASE_TIMING <name> took 1.23s (t+10.50s)``
    where ``t+`` is the time since this module was imported (process start),
    so a workflow log can be turned into a timeline with a simple grep for
    ``PHASE_TIMING``. The timing is logged even if the block raises.
    """
    if not os.environ.get(ENABLE_ENV_VAR):
        yield
        return
    start = time.monotonic()
    try:
        yield
    finally:
        now = time.monotonic()
        try:
            default_logger().debug(
                f"PHASE_TIMING {name} took {now - start:.2f}s (t+{now - _PROCESS_START:.2f}s)"
            )
        except Exception:  # pragma: no cover - logging must never break a scan
            pass
