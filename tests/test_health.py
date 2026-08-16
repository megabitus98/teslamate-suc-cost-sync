import time
import urllib.error
import urllib.request

import pytest

from suc_cost_sync import main


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, resp.read()


def test_health_reports_503_once_passes_stop():
    """The probe has to see a stuck service. home-cost-sync's stayed 200 through
    491 failed passes on 2026-08-15, which is how the wrong costs went unseen."""
    state = {"last_ok": time.monotonic()}
    server = main._start_health_server(state, stale_after_s=60, port=0)
    url = "http://127.0.0.1:%d/health" % server.server_address[1]
    try:
        assert _get(url) == (200, b"ok")

        state["last_ok"] = time.monotonic() - 3600  # an hour with no good pass
        with pytest.raises(urllib.error.HTTPError) as err:
            _get(url)
        assert err.value.code == 503
        assert b"no successful pass" in err.value.read()

        state["last_ok"] = time.monotonic()  # a pass succeeds -> healthy again
        assert _get(url) == (200, b"ok")
    finally:
        server.shutdown()
        server.server_close()
