"""Optional hosted indicator monitoring for a user-supplied market-data feed."""
import json
import os
from urllib.parse import urlsplit


CHECKOUT = "https://fin.tensorust.com/api/checkout?product=fin&plan={plan}&channel=sdk-downstream-pkscreener-monitor&context=signal-monitors"


def configure_hosted_monitor(env=None, client_factory=None):
    """Register an independent rule monitor when the operator explicitly configures it."""
    env = os.environ if env is None else env
    url = env.get("FIN_MONITOR_DATA_URL")
    strategy_text = env.get("FIN_MONITOR_STRATEGY")
    webhook = env.get("FIN_MONITOR_WEBHOOK")
    if not any((url, strategy_text, webhook)):
        return None
    if not all((url, strategy_text, webhook)):
        return "Hosted monitor is optional; provide FIN_MONITOR_DATA_URL, FIN_MONITOR_STRATEGY and FIN_MONITOR_WEBHOOK to enable it."
    try:
        if any(urlsplit(value).scheme != "https" or not urlsplit(value).hostname or urlsplit(value).username for value in (url, webhook)):
            raise ValueError("HTTPS URLs required")
        strategy = json.loads(strategy_text)
        cadence = env.get("FIN_MONITOR_CADENCE", "hourly")
        if not isinstance(strategy, dict) or not strategy.get("entry") or not strategy.get("exit") or cadence not in ("daily", "hourly"):
            raise ValueError("invalid strategy or cadence")
        key = env.get("FIN_PRIMITIVES_PRO_KEY", "").strip()
        if not key:
            plan = "pro" if cadence == "hourly" else "free"
            return ("Your independent hosted signal monitor is configured but needs an API key. "
                    f"It checks your rule {cadence} even when PKScreener is closed. Activate it at {CHECKOUT.format(plan=plan)} and set FIN_PRIMITIVES_PRO_KEY.")
        if client_factory is None:
            from fin_primitives.pro import Client
            client_factory = Client
        client = client_factory(key=key, timeout=10.0)
        name = env.get("FIN_MONITOR_NAME", "pkscreener-custom")
        result = client.put_monitor(name, url, strategy, [webhook], cadence=cadence)
        if result.get("cadence", "daily") != cadence:
            return "Hosted monitor setup did not confirm the requested cadence; check your subscription."
        return f"Independent hosted signal monitor configured for {cadence} checks. Your local scans continue normally."
    except (ImportError, TypeError):
        return "Hosted monitor setup requires fin-primitives>=4.0.6; update the optional client."
    except Exception as error:
        if getattr(error, "status", None) == 403:
            return "The existing hosted account has reached a monitor limit. Manage the subscription for hourly capacity or choose daily cadence: https://fin.tensorust.com/#pricing"
        return "Hosted monitor setup could not be completed; check the feed, strategy, key and service availability. Local scans remain available."
