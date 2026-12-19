from pkscreener.classes.HostedSignalMonitor import configure_hosted_monitor


def test_hosted_monitor_requires_explicit_configuration():
    assert configure_hosted_monitor({}, lambda **kwargs: None) is None
    message = configure_hosted_monitor({"FIN_MONITOR_DATA_URL": "https://example.com/bars.csv"})
    assert "provide FIN_MONITOR_DATA_URL" in message


def test_monitor_registration_and_contextual_offer():
    env = {
        "FIN_MONITOR_DATA_URL": "https://example.com/bars.csv",
        "FIN_MONITOR_WEBHOOK": "https://example.com/alerts",
        "FIN_MONITOR_STRATEGY": '{"entry":"close>1","exit":"close<1"}',
    }
    assert "sdk-downstream-pkscreener-monitor" in configure_hosted_monitor(env)
    calls = []

    class Client:
        def __init__(self, key, timeout):
            assert key == "fpp_live_mock" and timeout == 10

        def put_monitor(self, name, url, strategy, webhooks, cadence):
            calls.append((name, url, strategy, webhooks, cadence))
            return {"cadence": cadence}

    result = configure_hosted_monitor({**env, "FIN_PRIMITIVES_PRO_KEY": "fpp_live_mock"}, Client)
    assert "configured for hourly" in result
    assert calls[0][-1] == "hourly"
