from datetime import datetime, timedelta, timezone
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock, patch
from datetime import datetime, timedelta, timezone
import pandas as pd
import requests

from pkscreener.classes import NewsSentiment
from pkscreener import globals as report_globals

notification_service = import_module("pkscreener.classes.NotificationService")


def setup_function():
    NewsSentiment._news_cache.clear()
    NewsSentiment._wire_cache = (0.0, ())




def test_fetch_news_outlooks_reports_request_failure_without_caching():
    with patch.object(NewsSentiment, "_get_market_wire_items", return_value=()), patch.object(
        NewsSentiment.requests, "get", side_effect=requests.Timeout("timed out")
    ) as get:
        outlooks = NewsSentiment.fetch_news_outlooks(["RELIANCE"])

    assert outlooks[0].tone == "unavailable"
    assert "timed out" in outlooks[0].error
    assert "RELIANCE" not in NewsSentiment._news_cache
    get.assert_called_once()




def test_fetch_news_outlooks_zero_limit_does_not_fetch():
    with patch.object(NewsSentiment.requests, "get") as get:
        assert NewsSentiment.fetch_news_outlooks(["TCS"], max_symbols=0) == []

    get.assert_not_called()


def test_fetch_news_outlooks_honors_explicit_limits_above_default():
    symbols = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]
    with patch.object(
        NewsSentiment,
        "_fetch_symbol_news",
        side_effect=lambda symbol, wire_items=(): NewsSentiment.StockNewsOutlook(
            symbol=symbol, tone="positive"
        ),
    ) as fetch:
        outlooks = NewsSentiment.fetch_news_outlooks(symbols, max_symbols=len(symbols))

    assert len(outlooks) == len(symbols)
    assert fetch.call_count == len(symbols)

def test_wire_matches_company_aliases_scores_indian_catalysts_and_deduplicates():
    now = datetime.now(timezone.utc)
    wire_items = (
        NewsSentiment._WireItem(
            title="HDFC Bank Q3 profit jumps 25% YoY, beats estimates",
            description="Strong retail loan growth",
            source="CNBC-TV18",
            url="https://www.cnbctv18.com/market/hdfc-bank-q3",
            published_at=now - timedelta(hours=1),
            search_blob="HDFC Bank Q3 profit jumps 25% YoY, beats estimates Strong retail loan growth",
        ),
        # Near-duplicate from another source should be deduplicated
        NewsSentiment._WireItem(
            title="HDFC Bank Q3 profit jumps 25% YoY and beats estimates",
            description="",
            source="Moneycontrol",
            url="https://www.moneycontrol.com/news/hdfc-bank-q3",
            published_at=now - timedelta(hours=2),
            search_blob="HDFC Bank Q3 profit jumps 25% YoY and beats estimates",
        ),
        NewsSentiment._WireItem(
            title="Sun Pharma receives USFDA Form 483 with 5 observations for Halol plant",
            description="",
            source="CNBC-TV18",
            url="https://www.cnbctv18.com/market/sunpharma-usfda",
            published_at=now - timedelta(hours=2),
            search_blob="Sun Pharma receives USFDA Form 483 with 5 observations for Halol plant",
        ),
        # Stale 5-day-old headline should be ignored
        NewsSentiment._WireItem(
            title="Sun Pharma bags order worth Rs 500 crore",
            description="",
            source="LiveMint",
            url="https://www.livemint.com/sunpharma-old",
            published_at=now - timedelta(days=5),
            search_blob="Sun Pharma bags order worth Rs 500 crore",
        ),
    )

    with patch.object(
        NewsSentiment, "_get_market_wire_items", return_value=wire_items
    ), patch.object(NewsSentiment, "_fetch_google_news_rss", return_value=[]):
        outlooks = NewsSentiment.fetch_news_outlooks(["HDFCBANK", "SUNPHARMA"])

    hdfc, sun = outlooks
    assert hdfc.tone.startswith("positive")
    assert len(hdfc.headlines) == 1
    assert "Earnings Beat" in hdfc.headlines[0].catalysts
    assert hdfc.headlines[0].age_label == "1h ago"

    assert sun.tone.startswith("negative")
    assert len(sun.headlines) == 1
    assert "USFDA 483/Action" in sun.headlines[0].catalysts


def test_promoter_discounted_block_sale_scores_negative():
    score, catalysts = NewsSentiment._score_headline(
        "Block deal: Promoter sells 4% stake at 6% discount"
    )
    assert score <= -0.05
    assert "Block Sale/Discount" in catalysts


def test_order_win_scores_positive():
    score, catalysts = NewsSentiment._score_headline(
        "Larsen & Toubro bags order worth Rs 2,500 crore in Middle East"
    )
    assert score >= 0.05
    assert "Order Win" in catalysts

def test_news_summary_uses_only_the_report_sample(monkeypatch):
    news_symbols = []
    monkeypatch.setattr(report_globals.configManager, "telegramSampleNumberRows", 2)

    def fake_fetch(symbols, max_symbols):
        news_symbols.extend(symbols)
        return list(symbols)

    news_module = NewsSentiment
    monkeypatch.setattr(news_module, "fetch_news_outlooks", fake_fetch)
    monkeypatch.setattr(
        news_module, "format_news_outlooks", lambda symbols: ",".join(symbols)
    )
    monkeypatch.setattr(
        news_module,
        "format_news_outlooks_html",
        lambda symbols: "html:" + ",".join(symbols),
    )

    regular_results = pd.DataFrame(
        {"LTP": [1, 2, 3, 4, 5, 6]}, index=["A", "B", "C", "D", "E", "F"]
    )
    assert report_globals._buildNewsOutlookSummaries(regular_results) == (
        "A,B",
        "html:A,B",
    )
    assert news_symbols == ["A", "B"]

    news_symbols.clear()
    intraday_results = pd.DataFrame(
        {"LTP": [1, 2, 3, 4, 5, 6], "EoDDiff": [1, 2, 3, 4, 5, 6]},
        index=["A", "B", "C", "D", "E", "F"],
    )
    assert report_globals._buildNewsOutlookSummaries(intraday_results) == (
        "E,F",
        "html:E,F",
    )
    assert news_symbols == ["E", "F"]


def test_news_summary_returns_only_matching_outlook_symbols(monkeypatch):
    outlooks = [
        NewsSentiment.StockNewsOutlook(symbol="AAA", tone="positive ✅"),
        NewsSentiment.StockNewsOutlook(symbol="BBB", tone="negative 🔴"),
        NewsSentiment.StockNewsOutlook(symbol="CCC", tone="neutral 🟠"),
    ]
    monkeypatch.setattr(
        NewsSentiment, "fetch_news_outlooks", lambda symbols, max_symbols: outlooks
    )

    results = pd.DataFrame(
        {"Stock": ["AAA", "BBB", "CCC"]},
        index=["AAA", "BBB", "CCC"],
    )
    plain, html, symbols = report_globals._buildNewsOutlookSummaries(
        results,
        is_news_scan=True,
        outlook_filter="negative",
        return_symbols=True,
    )

    assert "BBB: negative" in plain
    assert "AAA" not in plain
    assert "BBB" in html
    assert symbols == ["BBB"]


def test_full_scan_news_summary_covers_every_result_symbol(monkeypatch):
    results = pd.DataFrame(
        {"Stock": [f"STOCK{index}" for index in range(8)]},
        index=[f"STOCK{index}" for index in range(8)],
    )
    fetched = []

    def fetch(symbols, max_symbols):
        fetched.extend(symbols)
        return [
            NewsSentiment.StockNewsOutlook(symbol=symbol, tone="neutral 🟠")
            for symbol in symbols
        ]

    monkeypatch.setattr(NewsSentiment, "fetch_news_outlooks", fetch)

    _, _, outlooks = report_globals._buildNewsOutlookSummaries(
        results, is_news_scan=True, return_outlooks=True
    )

    assert fetched == list(results["Stock"])
    assert [outlook.symbol for outlook in outlooks] == fetched


def test_console_news_outlook_summary_is_narrow_and_limited_to_five():
    outlooks = [
        NewsSentiment.StockNewsOutlook(
            symbol=f"STOCK{index}",
            tone="positive",
            headlines=(
                NewsSentiment.NewsHeadline(
                    title="Long headline",
                    source="Source",
                    url=f"https://news.test/{index}/" + "x" * 300,
                    compound_score=0.5,
                ),
            ),
        )
        for index in range(7)
    ]

    summary = report_globals._formatNewsOutlookConsoleSummary(outlooks)

    assert all(f"STOCK{index}" in summary for index in range(5))
    assert "STOCK5" not in summary
    assert "https://news.test" not in summary


def test_telegram_caption_formatter_preserves_regular_and_intraday_context():
    regular_results = pd.DataFrame(
        {
            "LTP": [123.4],
            "%Chng": ["2.5 %"],
            "volume": ["1.8x"],
        },
        index=["TCS"],
    )
    caption, formatted = report_globals._formatTelegramScanCaption(
        regular_results, "Daily scan", "<i>elapsed</i>"
    )
    assert caption == "Daily scan"
    assert "TCS" in formatted
    assert "Vol" in formatted
    assert "<i>elapsed</i>" in formatted

    intraday_results = pd.DataFrame(
        {"LTP": [123.4], "DayHighDiff": ["1.5%"], "EoDDiff": ["-0.4%"]},
        index=["INFY"],
    )
    caption, formatted = report_globals._formatTelegramScanCaption(
        intraday_results, "Intraday scan", "<i>elapsed</i>"
    )
    assert caption == "<b>Intraday Analysis</b>:Intraday scan"
    assert "INFY" in formatted
    assert "Hgh" in formatted
    assert "EoD" in formatted

    intraday_eod_results = pd.DataFrame(
        {"EoDLTP": [125.0], "DayHighDiff": ["1.5%"], "EoDDiff": ["1.6"]},
        index=["INFY"],
    )
    _, formatted_eod = report_globals._formatTelegramScanCaption(
        intraday_eod_results, "Intraday scan", "<i>elapsed</i>"
    )
    assert "EoDLTP" not in formatted_eod
    assert "LTP" in formatted_eod


def test_news_summary_stays_within_telegram_message_limit():
    outlook = NewsSentiment.StockNewsOutlook(
        symbol="TCS",
        tone="neutral",
        headlines=(
            NewsSentiment.NewsHeadline(
                title="Headline " + "x" * 2000,
                source="Source",
                url="https://news.test/" + "a" * 2000,
                compound_score=0,
            ),
            NewsSentiment.NewsHeadline(
                title="Second headline",
                source="Source",
                url="https://news.test/second",
                compound_score=0,
            ),
        ),
    )
    summary = NewsSentiment.format_news_outlooks([outlook])

    assert len(summary) <= NewsSentiment.MAX_SUMMARY_LENGTH + 50
    assert "Additional headlines omitted" in summary


def test_telegram_news_headlines_are_escaped_hyperlinks():
    outlook = NewsSentiment.StockNewsOutlook(
        symbol="TCS",
        tone="positive",
        headlines=(
            NewsSentiment.NewsHeadline(
                title="Profit & <growth>",
                source="News & Co",
                url="https://news.test/item?a=1&b=2",
                compound_score=0.5,
            ),
        ),
    )

    summary = NewsSentiment.format_news_outlooks_html([outlook])

    assert (
        '<a href="https://news.test/item?a=1&amp;b=2">'
        "Profit &amp; &lt;growth&gt;</a> (News &amp; Co)"
    ) in summary
    assert "https://news.test/item?a=1&b=2" not in summary


def test_news_outlook_html_report_is_branded_sortable_and_includes_every_symbol(
    tmp_path,
):
    outlooks = [
        NewsSentiment.StockNewsOutlook(
            symbol=f"STOCK{index}",
            tone="negative 🔴" if index == 1 else "positive ✅",
            headlines=(
                NewsSentiment.NewsHeadline(
                    title=f"Headline {index} & <market>",
                    source="Source",
                    url=f"https://news.test/{index}",
                    compound_score=0.5,
                ),
            ),
        )
        for index in range(40)
    ]
    report_path = tmp_path / "news-outlook.html"

    NewsSentiment.write_news_outlook_html_report(
        outlooks, str(report_path), "Daily scan"
    )
    report = report_path.read_text(encoding="utf-8")

    assert 'alt="PKScreener logo"' in report
    assert "<table id=\"newsTable\">" in report
    assert 'onclick="sortNews(0)"' in report
    assert 'onclick="sortNews(1)"' in report
    assert 'onclick="sortNews(2)"' in report
    assert 'onclick="sortNews(3)"' in report
    assert "function sortNews(column)" in report
    assert "🟢" in report and "🔴" in report
    assert "Headline 1 &amp; &lt;market&gt;" in report
    assert all(f"STOCK{index}" in report for index in range(40))
    assert all(f"https://news.test/{index}" in report for index in range(40))


def test_news_report_is_appended_to_scan_media_group(monkeypatch, tmp_path):
    existing_attachment = {"FILEPATH": "scan.png", "CAPTION": "Scan results"}
    monkeypatch.setattr(
        report_globals,
        "media_group_dict",
        {"ATTACHMENTS": [existing_attachment]},
    )
    monkeypatch.setattr(
        report_globals.Archiver, "get_user_data_dir", lambda: str(tmp_path)
    )
    outlooks = [
        NewsSentiment.StockNewsOutlook(symbol="TCS", tone="positive ✅")
    ]

    report_path = report_globals._addNewsOutlookHtmlAttachment(
        outlooks, "Daily scan", "PKS_X_12"
    )

    assert report_path.endswith("PKS_X_12_News_Outlook.html")
    assert report_globals.media_group_dict["ATTACHMENTS"] == [
        existing_attachment,
        {"FILEPATH": report_path, "CAPTION": "📰 News outlook for these stocks"},  # scan title is not repeated within one post
    ]
    with open(report_path, encoding="utf-8") as report_file:
        assert "TCS" in report_file.read()


def test_finish_screening_does_not_send_news_as_separate_message(monkeypatch):
    sent = []
    monkeypatch.setattr(
        report_globals,
        "userPassedArgs",
        SimpleNamespace(options="", log=True, user="12345"),
    )
    monkeypatch.setattr(report_globals, "media_group_dict", {"NEWS": "recent headlines"})
    monkeypatch.setattr(
        report_globals,
        "sendMessageToTelegramChannel",
        lambda **kwargs: sent.append(kwargs),
    )

    with patch.dict("os.environ", {"RUNNER": "test-runner"}):
        report_globals.finishScreening(
            downloadOnly=False,
            testing=True,
            stockDictPrimary={},
            configManager=Mock(),
            loadCount=0,
            testBuild=True,
            screenResults=None,
            saveResults=None,
        )

    assert sent == [
        {"mediagroup": True, "user": "12345"},
    ]


def test_notification_service_preserves_only_explicit_html_messages():
    html_message = (
        'Recent headlines: <a href="https://news.test/article">'
        "Company news</a>"
    )
    user_args = SimpleNamespace(
        log=True, telegram=False, user=None, monitor=False, options=""
    )

    with patch.object(notification_service, "send_message") as send_message:
        notification_service.send_message_to_telegram_channel_impl(
            message=html_message,
            user="12345",
            message_is_html=True,
            user_passed_args=user_args,
        )
        notification_service.send_message_to_telegram_channel_impl(
            message="Plain <text> & safe",
            user="12345",
            user_passed_args=user_args,
        )

    assert send_message.call_args_list[0].kwargs == {"userID": "12345"}
    assert send_message.call_args_list[0].args == (html_message,)
    assert send_message.call_args_list[2].kwargs == {"userID": "12345"}
    assert send_message.call_args_list[2].args == ("Plain *text> n safe",)
