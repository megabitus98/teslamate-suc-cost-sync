import logging
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import psycopg

from . import db, sync
from .config import load_config
from .fx import FxCache
from .suc_client import SucClient

log = logging.getLogger(__name__)


def _start_health_server(state, stale_after_s: float, port: int = 8080) -> HTTPServer:
    """Unhealthy once no pass has succeeded for stale_after_s. A probe that is
    green whatever happens is worse than no probe: home-cost-sync ran 491
    consecutive failed passes behind a 200 OK on 2026-08-15 and nothing
    noticed until the charge costs came out wrong."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            stale_s = time.monotonic() - state["last_ok"]
            ok = stale_s < stale_after_s
            body = b"ok" if ok else f"no successful pass for {stale_s:.0f}s".encode()
            self.send_response(200 if ok else 503)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _connect(dsn):
    """Open a keepalive'd connection and ensure our tables exist. libpq
    keepalives stop postgres from dropping the connection while a long backfill
    sits idle between SUC API calls."""
    conn = psycopg.connect(dsn, keepalives=1, keepalives_idle=30,
                           keepalives_interval=10, keepalives_count=5,
                           prepare_threshold=None)
    # Autocommit so each write_correction/mark_skip conn.transaction() is a real
    # BEGIN/COMMIT. Without it the SELECT in fetch_candidates opens an implicit
    # transaction that never commits, the per-charge transaction() degrades to a
    # savepoint, and nothing is ever persisted.
    # prepare_threshold=None: a TeslaMate migration that changes a queried
    # column's type makes postgres reject every reuse of an already-prepared
    # plan ('cached plan must not change result type'), and the connection stays
    # alive so _healthy_conn never replaces it — the service then fails every
    # pass until restarted by hand (home-cost-sync, 2026-08-15).
    conn.autocommit = True
    db.ensure_table(conn)
    return conn


def _healthy_conn(conn, dsn):
    """Reuse the connection if it's alive (rolling back any aborted txn),
    otherwise replace it. A dropped connection — the crash we used to die on —
    now just reconnects on the next pass."""
    if conn is not None and not conn.closed:
        try:
            conn.rollback()
            return conn
        except Exception:
            log.warning("db connection lost; reconnecting")
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    return _connect(dsn)


def run_pass(cfg, conn, suc, fx, floor) -> dict:
    suc.clear_cache()
    tally = Counter()
    for row in db.fetch_candidates(conn, cfg.car_id, floor):
        tally[sync.process_charge(cfg, conn, suc, fx, row)] += 1
    if tally:
        log.info("pass complete: %s", dict(tally))
    return dict(tally)


def main() -> None:
    cfg = load_config()
    logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    state = {"last_ok": time.monotonic()}
    _start_health_server(state, cfg.stale_after_s)

    startup = datetime.now(timezone.utc).replace(microsecond=0)
    floor = cfg.backfill_since if cfg.backfill_on_start else startup.isoformat(sep=" ")
    log.info("starting; target=%s energy=%s dry_run=%s floor=%s",
             cfg.target_currency, cfg.energy_source, cfg.dry_run, floor)

    with httpx.Client() as http:
        suc = SucClient(cfg.suc_base_url, cfg.suc_api_key, http,
                        min_interval_s=cfg.suc_min_interval_s)
        fx = FxCache(cfg.fx_base_url, http)
        conn = None
        while True:
            try:
                conn = _healthy_conn(conn, cfg.teslamate_dsn)
                run_pass(cfg, conn, suc, fx, floor)
                state["last_ok"] = time.monotonic()
            except Exception:
                log.exception("poll pass failed; retrying next interval")
            time.sleep(cfg.poll_interval_s)


if __name__ == "__main__":
    main()
