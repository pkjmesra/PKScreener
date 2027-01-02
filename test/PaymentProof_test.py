"""Offline tests for the Pay flow: UTR extraction, the awaiting window, and the bot handlers (Telegram and Gmail mocked)."""
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import pytest

import pkscreener.pkscreenerbot as bot
from pkscreener.classes.bot import PaymentProof
from pkscreener.classes.tui import upiqr


def test_utr_candidates_keeps_only_twelve_digit_runs_in_order():
    text = "Ref 123456789012 paid ₹100, phone 9876543210, acct 1234567890123, again 123456789012, last 987654321098"
    assert PaymentProof.utr_candidates(text) == ["123456789012", "987654321098"]


def test_utr_candidates_handles_empty_and_none():
    assert PaymentProof.utr_candidates("") == []
    assert PaymentProof.utr_candidates(None) == []


def test_awaiting_window_expires():
    PaymentProof.markAwaiting(42, now=1000.0)
    assert PaymentProof.isAwaiting(42, now=1000.0 + PaymentProof.AWAIT_SECONDS)
    assert not PaymentProof.isAwaiting(42, now=1000.0 + PaymentProof.AWAIT_SECONDS + 1)
    assert not PaymentProof.isAwaiting(42, now=1001.0)  # expired entries are dropped


def test_awaiting_can_be_cleared_and_is_per_user():
    PaymentProof.markAwaiting(7)
    PaymentProof.markAwaiting(8)
    PaymentProof.clearAwaiting(7)
    assert not PaymentProof.isAwaiting(7)
    assert PaymentProof.isAwaiting(8)
    PaymentProof.clearAwaiting(8)


def test_ocr_reports_no_engine_as_none_not_as_empty_text():
    assert PaymentProof.ocr_text("/nonexistent/screenshot.jpg") is None


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract is not installed here")
def test_ocr_reads_a_utr_from_a_rendered_image():
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (900, 120), "white")
    ImageDraw.Draw(image).text((20, 40), "UPI Ref No 123456789012", fill="black")
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "shot.png")
        image.save(path)
        text = PaymentProof.ocr_text(path)
    assert "123456789012" in PaymentProof.utr_candidates(text)


def test_payment_qr_file_is_the_embedded_code():
    assert os.path.isfile(PaymentProof.QR_PATH)
    assert PaymentProof.UPI_ID == upiqr.UPI_ID == "PKScreener@APL"


class TestPaymentHandlers(unittest.TestCase):
    def setUp(self):
        PaymentProof._awaiting.clear()
        for name, value in (
            ("default_markup", MagicMock(return_value="markup")),
            ("shareUpdateWithChannel", MagicMock()),
            ("sendAnalytics", MagicMock()),
            ("_shouldAvoidResponse", MagicMock(return_value=False)),
            ("bot_available", True),
        ):
            p = patch.object(bot, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.user = MagicMock(id=111, first_name="Asha", username="asha")

    def _message_update(self, text="", photo=False):
        update = MagicMock()
        update.callback_query = None
        update.effective_user = self.user
        update.effective_chat.id = 5
        update.message.from_user = self.user
        update.message.text = text
        update.effective_message = update.message
        update.message.photo = [MagicMock(), MagicMock()] if photo else []
        return update

    def _callback_update(self, data):
        update = MagicMock()
        update.callback_query.data = data
        update.callback_query.from_user = self.user
        update.callback_query.message.chat_id = 5
        update.effective_user = self.user
        update.effective_chat.id = 5
        return update

    def _reply(self, update):
        args, kwargs = update.message.reply_text.call_args
        return args[0] if args else kwargs["text"]

    def test_pay_sends_the_permanent_qr_with_one_confirm_button(self):
        context = MagicMock()
        with patch.object(bot, "alertSubscriptionsAvailable", return_value=True), \
             patch.object(bot, "PKEnvironment", MagicMock(return_value=MagicMock(SUBSCRIPTION_ENABLED="1"))):
            result = bot.showPayment(self._message_update("/pay"), context)
        self.assertEqual(result, bot.START_ROUTES)
        kwargs = context.bot.send_photo.call_args.kwargs
        self.assertEqual(kwargs["parse_mode"], "HTML")
        self.assertIn("PKScreener@APL", kwargs["caption"])
        buttons = [b.callback_data for row in kwargs["reply_markup"].inline_keyboard for b in row]
        self.assertEqual(buttons, ["PAYDONE", "start"])

    def test_confirm_button_asks_for_screenshot_or_utr_and_arms_the_window(self):
        context = MagicMock()
        bot.payDone(self._callback_update("PAYDONE"), context)
        self.assertTrue(PaymentProof.isAwaiting(111))
        self.assertIn("screenshot", context.bot.send_message.call_args.kwargs["text"])

    def test_pay_is_refused_while_subscriptions_are_owner_only(self):
        context = MagicMock()
        with patch.object(bot, "alertSubscriptionsAvailable", return_value=False):
            bot.showPayment(self._message_update("/pay"), context)
        context.bot.send_photo.assert_not_called()
        self.assertIn("not open yet", context.bot.send_message.call_args.kwargs["text"])

    def test_photo_without_a_pay_step_gets_a_hint_and_is_not_downloaded(self):
        update = self._message_update(photo=True)
        bot.paymentPhotoHandler(update, MagicMock())
        update.message.photo[-1].get_file.assert_not_called()
        self.assertIn("Tap 💳 Pay first", self._reply(update))

    def test_screenshot_with_a_utr_is_checked_and_the_window_closes(self):
        PaymentProof.markAwaiting(111)
        update = self._message_update(photo=True)
        with patch.object(PaymentProof, "ocr_text", return_value="Paid to PKScreener. UTR 123456789012"), \
             patch.object(bot.PKGmailReader, "matchUTR", return_value={"amountPaid": "100"}) as match, \
             patch.object(PaymentProof, "recordClaim", return_value=(PaymentProof.NEW, None)), \
             patch.object(bot, "DBManager", MagicMock()):
            bot.paymentPhotoHandler(update, MagicMock())
        match.assert_called_once_with(utr="123456789012")
        self.assertIn("Payment received", self._reply(update))
        self.assertFalse(PaymentProof.isAwaiting(111))

    def test_screenshot_without_readable_utr_asks_for_the_number(self):
        PaymentProof.markAwaiting(111)
        update = self._message_update(photo=True)
        with patch.object(PaymentProof, "ocr_text", return_value="no numbers here"):
            bot.paymentPhotoHandler(update, MagicMock())
        self.assertIn("type it instead", self._reply(update))
        self.assertTrue(PaymentProof.isAwaiting(111))

    def test_no_ocr_engine_asks_for_the_typed_utr(self):
        PaymentProof.markAwaiting(111)
        update = self._message_update(photo=True)
        with patch.object(PaymentProof, "ocr_text", return_value=None):
            bot.paymentPhotoHandler(update, MagicMock())
        self.assertIn("type the 12-digit UTR", self._reply(update))

    def test_typed_utr_while_awaiting_is_checked_by_the_text_handler(self):
        PaymentProof.markAwaiting(111)
        update = self._message_update(text="my utr is 123456789012")
        with patch.object(bot.PKGmailReader, "matchUTR", return_value=None) as match:
            bot.natural_language_handler(update, MagicMock())
        match.assert_called_once_with(utr="123456789012")
        self.assertIn("No payment found yet", self._reply(update))

    def test_slash_check_without_number_arms_the_window(self):
        update = self._message_update(text="/check")
        with patch.object(bot, "registerUser", MagicMock()):
            bot.matchUTR(update, MagicMock())
        self.assertTrue(PaymentProof.isAwaiting(111))
        self.assertNotIn("/check", self._reply(update))


if __name__ == "__main__":
    unittest.main()


# ---- claim ledger (bot side): the writer credits, the bot only records claims --------------------------------
LEDGER_DDL = (
    """CREATE TABLE IF NOT EXISTS paymentclaims(
           id INTEGER PRIMARY KEY AUTOINCREMENT, utr TEXT NOT NULL, userId INTEGER NOT NULL,
           amount REAL DEFAULT 0, claimedAt TEXT DEFAULT '', status TEXT DEFAULT 'open',
           notified INTEGER DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS paymentledger(
           utr TEXT PRIMARY KEY, userId INTEGER NOT NULL, amount REAL DEFAULT 0, creditedAt TEXT DEFAULT '')""",
)
UTR = "123456789012"


@pytest.fixture
def ledger():
    import sqlite3
    conn = sqlite3.connect(":memory:")
    for ddl in LEDGER_DDL:
        conn.execute(ddl)
    conn.commit()
    yield conn
    conn.close()


def _rows(conn):
    return [tuple(r) for r in conn.execute("SELECT userId, status, notified FROM paymentclaims ORDER BY id")]


def test_ledger_is_unavailable_until_the_writer_has_created_the_tables():
    import sqlite3
    bare = sqlite3.connect(":memory:")
    assert PaymentProof.recordClaim(bare, UTR, 1, 100, "t") == (PaymentProof.UNAVAILABLE, None)
    assert not PaymentProof.ledgerReady(bare)


def test_first_claim_is_open_for_the_writer_and_is_not_notified_by_the_bot(ledger):
    assert PaymentProof.recordClaim(ledger, UTR, 1, 100, "t") == (PaymentProof.NEW, None)
    assert _rows(ledger) == [(1, "open", 0)]


def test_same_account_again_is_a_duplicate_with_no_second_open_claim(ledger):
    PaymentProof.recordClaim(ledger, UTR, 1, 100, "t")
    assert PaymentProof.recordClaim(ledger, UTR, 1, 100, "t") == (PaymentProof.DUPLICATE, 1)
    assert _rows(ledger) == [(1, "open", 0), (1, "duplicate", 1)]


def test_another_account_while_the_first_claim_is_open_is_taken(ledger):
    PaymentProof.recordClaim(ledger, UTR, 1, 100, "t")
    assert PaymentProof.recordClaim(ledger, UTR, 2, 100, "t") == (PaymentProof.TAKEN, 1)
    assert _rows(ledger) == [(1, "open", 0), (2, "misuse", 1)]


def test_another_account_after_the_writer_credited_the_utr_is_taken(ledger):
    ledger.execute("INSERT INTO paymentledger VALUES(?,?,?,?)", (UTR, 1, 100, "t"))
    ledger.commit()
    assert PaymentProof.recordClaim(ledger, UTR, 2, 100, "t") == (PaymentProof.TAKEN, 1)
    assert PaymentProof.recordClaim(ledger, UTR, 1, 100, "t") == (PaymentProof.DUPLICATE, 1)


def test_the_bot_never_inserts_into_the_ledger(ledger):
    PaymentProof.recordClaim(ledger, UTR, 1, 100, "t")
    PaymentProof.recordClaim(ledger, UTR, 2, 100, "t")
    assert ledger.execute("SELECT COUNT(*) FROM paymentledger").fetchone()[0] == 0


def test_a_reuse_alert_goes_to_the_owner_and_to_the_first_account():
    sent = []
    fake = MagicMock(send_message=lambda text, userID: sent.append((userID, text)))
    with patch("PKDevTools.classes.Telegram", fake), \
         patch.object(bot, "PKEnvironment", MagicMock(return_value=MagicMock(chat_idADMIN="99"))):
        bot._alertPaymentReuse(2, 1, UTR)
    recipients = [uid for uid, _ in sent]
    assert recipients == ["99", 1]
    assert UTR in sent[0][1]
    assert UTR not in sent[1][1] and "9012" in sent[1][1]


def test_a_failing_alert_never_breaks_the_reply():
    with patch("PKDevTools.classes.Telegram", MagicMock(send_message=MagicMock(side_effect=RuntimeError("down")))), \
         patch.object(bot, "PKEnvironment", MagicMock(return_value=MagicMock(chat_idADMIN="99"))):
        bot._alertPaymentReuse(2, 1, UTR)  # must not raise


def test_an_unreadable_amount_is_not_claimed():
    user = MagicMock(id=111)
    with patch.object(bot.PKGmailReader, "matchUTR", return_value={"amountPaid": "oops"}), \
         patch.object(bot.PaymentProof, "recordClaim") as claim:
        card, matched = bot._checkUtr(user, UTR)
    claim.assert_not_called()
    assert "could not read the amount" in card.lower()


def test_qr_image_falls_back_to_the_embedded_matrix_when_the_file_is_not_bundled(tmp_path, monkeypatch):
    """PyInstaller builds do not always carry resources/: the bot then renders the same code in memory."""
    import io
    from PIL import Image
    from pkscreener.classes.bot import PaymentProof
    from pkscreener.classes.tui import upiqr
    monkeypatch.setattr(PaymentProof, "QR_PATH", str(tmp_path / "missing.png"))
    img = PaymentProof.qr_image()
    assert isinstance(img, io.BytesIO)
    with Image.open(io.BytesIO(img.getvalue())) as decoded:
        assert decoded.format == "PNG" and decoded.size[0] == decoded.size[1] > 0
    assert img.getvalue() == upiqr.render_png()


def test_qr_image_uses_the_committed_file_when_it_is_there(tmp_path, monkeypatch):
    from pkscreener.classes.bot import PaymentProof
    path = tmp_path / "qr.png"
    path.write_bytes(b"\x89PNG-test")
    monkeypatch.setattr(PaymentProof, "QR_PATH", str(path))
    with PaymentProof.qr_image() as f:
        assert f.read() == b"\x89PNG-test"


def test_qr_image_downloads_from_github_once_and_caches_it(tmp_path, monkeypatch):
    """Not bundled and not cached: the PNG is fetched from GitHub and kept locally for the next send."""
    import io
    from pkscreener.classes.bot import PaymentProof
    monkeypatch.setattr(PaymentProof, "QR_PATH", str(tmp_path / "missing.png"))
    monkeypatch.setattr(PaymentProof, "QR_CACHE", str(tmp_path / "cache" / "qr.png"))
    png = b"\x89PNG\r\n\x1a\n" + b"payload"
    calls = []

    def fake_download(*a, **k):
        calls.append(1)
        return png

    assert PaymentProof.qr_image(download=fake_download).getvalue() == png
    assert (tmp_path / "cache" / "qr.png").read_bytes() == png
    with PaymentProof.qr_image(download=fake_download) as cached:      # second time: from the cache, no download
        assert cached.read() == png
    assert len(calls) == 1


def test_qr_image_renders_locally_when_the_download_fails_or_is_not_a_png(tmp_path, monkeypatch):
    import io
    from pkscreener.classes.bot import PaymentProof
    from pkscreener.classes.tui import upiqr
    monkeypatch.setattr(PaymentProof, "QR_PATH", str(tmp_path / "missing.png"))
    monkeypatch.setattr(PaymentProof, "QR_CACHE", str(tmp_path / "cache" / "qr.png"))
    for download in (lambda *a, **k: None, lambda *a, **k: b"<html>not an image</html>"):
        img = PaymentProof.qr_image(download=download)
        assert isinstance(img, io.BytesIO) and img.getvalue() == upiqr.render_png()
    assert not (tmp_path / "cache" / "qr.png").exists()                # nothing bad was cached


def test_download_rejects_a_network_error_without_raising(monkeypatch):
    import urllib.request
    from pkscreener.classes.bot import PaymentProof

    def boom(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    assert PaymentProof._download_qr() is None
