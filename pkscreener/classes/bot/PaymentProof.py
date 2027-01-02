"""
UPI payment proof for the Telegram bot: the permanent PKScreener@APL QR code, reading a UTR out of a
payment screenshot, and the short "waiting for your payment proof" window that follows the Pay button.

Pure helpers plus one OCR call, so the bot handlers stay thin and the logic is unit-testable offline:

* ``utr_candidates(text)`` returns the 12-digit numbers in ``text`` (a typed message or OCR output).
* ``ocr_text(path)`` reads a screenshot with Tesseract when it is installed; ``None`` means "no OCR engine
  here", which the bot reports as "type your UTR instead" rather than as a failure of the payment.
* ``markAwaiting / isAwaiting / clearAwaiting`` remember which users were asked for a screenshot or UTR.
  The window is in memory and expires after ``AWAIT_SECONDS``: a restart simply asks the user to tap Pay again.

Nothing here decides whether a payment is valid; that is ``PKGmailReader.matchUTR`` (PKDevTools), called by the bot.
"""
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Dict, List, Optional

from pkscreener.classes.tui import upiqr

logger = logging.getLogger(__name__)

QR_PATH = upiqr.PNG_PATH
UPI_ID = upiqr.UPI_ID
AWAIT_SECONDS = 15 * 60
MAX_CANDIDATES = 3  # each candidate costs Gmail lookups, so only the first few numbers are checked

# A UPI UTR is a 12-digit number; a longer or shorter digit run is not one.
_UTR_RE = re.compile(r"(?<!\d)\d{12}(?!\d)")
_awaiting: Dict[int, float] = {}


QR_URL = "https://raw.githubusercontent.com/pkjmesra/PKScreener/main/pkscreener/resources/UPI_PKScreener_APL_QR.png"
QR_CACHE = os.path.join(tempfile.gettempdir(), "pkscreener_cache", "UPI_PKScreener_APL_QR.png")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _download_qr(url=QR_URL, timeout=10):
    """The committed PNG from GitHub, or None. Only a real PNG is accepted."""
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = resp.read(1 << 20)
    except Exception as e:
        logger.warning(f"QR download failed: {e}")
        return None
    return data if data.startswith(_PNG_MAGIC) else None


def qr_image(download=_download_qr):
    """The UPI QR as an image for Telegram, in this order:
    the PNG bundled with the deployment, the cached copy, the PNG downloaded from GitHub (then cached), and finally
    the same matrix rendered in memory (which needs no network)."""
    import io
    if os.path.isfile(QR_PATH):
        return open(QR_PATH, "rb")
    if os.path.isfile(QR_CACHE):
        return open(QR_CACHE, "rb")
    data = download()
    if data and data.startswith(_PNG_MAGIC):      # never cache or send anything that is not a PNG
        try:
            os.makedirs(os.path.dirname(QR_CACHE), exist_ok=True)
            tmp = QR_CACHE + ".part"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, QR_CACHE)
        except OSError as e:
            logger.warning(f"Could not cache the QR: {e}")
        return io.BytesIO(data)
    return io.BytesIO(upiqr.render_png())


def utr_candidates(text) -> List[str]:
    """The distinct 12-digit numbers in ``text``, in the order they appear."""
    found: List[str] = []
    for match in _UTR_RE.findall(str(text or "")):
        if match not in found:
            found.append(match)
    return found


def ocr_text(image_path: str, timeout: int = 20) -> Optional[str]:
    """Text recognised in the image, '' when nothing was read, or None when no OCR engine is available."""
    try:
        import pytesseract
        from PIL import Image
        return pytesseract.image_to_string(Image.open(image_path))
    except ImportError:
        pass
    except Exception:  # pytesseract present but the tesseract binary is missing or the image is unreadable
        return None
    executable = shutil.which("tesseract")
    if not executable:
        return None
    try:
        done = subprocess.run([executable, image_path, "stdout"], capture_output=True, text=True,
                              timeout=timeout, check=False)
    except Exception:
        return None
    return done.stdout if done.returncode == 0 else None


def markAwaiting(userId, now: Optional[float] = None) -> None:
    _awaiting[int(userId)] = (time.monotonic() if now is None else now) + AWAIT_SECONDS


def isAwaiting(userId, now: Optional[float] = None) -> bool:
    expiry = _awaiting.get(int(userId))
    if expiry is None:
        return False
    if (time.monotonic() if now is None else now) > expiry:
        _awaiting.pop(int(userId), None)
        return False
    return True


def clearAwaiting(userId) -> None:
    _awaiting.pop(int(userId), None)


def removeFile(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


# ----------------------------------------------------------------------------------------------------------------
# Claim ledger (the bot's side). The writer job (PKBrokers db_writer / payment_ledger) is the one that credits a
# UTR, and it does so once: the earliest claim wins. The bot only appends claims; it never credits anything itself.
# Schema identical to PKBrokers pkbrokers/scripts/payment_ledger.py (which creates it).
# ----------------------------------------------------------------------------------------------------------------
NEW = "new"              # first claim: the writer will credit it
DUPLICATE = "duplicate"  # this account already has this UTR
TAKEN = "taken"          # another account already claimed or was credited this UTR
UNAVAILABLE = "unavailable"  # the ledger tables are not in this database yet, so nothing can be credited safely

_claimLock = threading.Lock()


def ledgerReady(conn) -> bool:
    names = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('paymentclaims','paymentledger')")}
    return names == {"paymentclaims", "paymentledger"}


def recordClaim(conn, utr, userId, amount, now: str):
    """
    Append this user's claim for ``utr`` (only after the payment emails confirmed it). Returns (outcome, firstUserId).

    ``firstUserId`` is the account that holds the UTR when the outcome is DUPLICATE or TAKEN, else None.
    The claim row is written with ``notified`` set when the bot itself tells the user (so the writer does not repeat it).
    """
    with _claimLock:
        if not ledgerReady(conn):
            return UNAVAILABLE, None
        credited = conn.execute("SELECT userId FROM paymentledger WHERE utr=?", (utr,)).fetchone()
        if credited is not None:
            if int(credited[0]) == int(userId):
                _append(conn, utr, userId, amount, now, "duplicate", notified=1)
                return DUPLICATE, int(credited[0])
            _append(conn, utr, userId, amount, now, "misuse", notified=1)
            return TAKEN, int(credited[0])
        first = conn.execute(
            "SELECT userId FROM paymentclaims WHERE utr=? AND status='open' ORDER BY id LIMIT 1", (utr,)).fetchone()
        if first is not None:
            if int(first[0]) == int(userId):
                _append(conn, utr, userId, amount, now, "duplicate", notified=1)
                return DUPLICATE, int(first[0])
            _append(conn, utr, userId, amount, now, "misuse", notified=1)
            return TAKEN, int(first[0])
        _append(conn, utr, userId, amount, now, "open", notified=0)
        return NEW, None


def _append(conn, utr, userId, amount, now, status, notified):
    conn.execute(
        "INSERT INTO paymentclaims(utr, userId, amount, claimedAt, status, notified) VALUES(?,?,?,?,?,?)",
        (utr, int(userId), float(amount or 0), now, status, int(notified)))
    conn.commit()  # the write-queue captures committed statements, so the claim reaches the writer
