import os
import pytest

psycopg = pytest.importorskip("psycopg")
DSN = os.getenv("TESLAMATE_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="set TESLAMATE_TEST_DSN to run DB tests")


def test_ensure_table_idempotent():
    from suc_cost_sync import db
    with psycopg.connect(DSN) as conn:
        db.ensure_table(conn)
        db.ensure_table(conn)  # second call must not raise
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('suc_cost_sync_log')")
            assert cur.fetchone()[0] is not None


def test_candidates_know_a_tesla_dc_charger():
    """TEMP tables shadow the real ones, so this is safe on any database."""
    from suc_cost_sync import db
    with psycopg.connect(DSN) as conn:
        conn.execute("""
            CREATE TEMP TABLE positions (id int, latitude numeric, longitude numeric);
            CREATE TEMP TABLE charging_processes (id int, start_date timestamp, end_date timestamp,
                charge_energy_used numeric, charge_energy_added numeric, cost numeric,
                car_id int, geofence_id int, position_id int);
            CREATE TEMP TABLE charges (charging_process_id int, fast_charger_present bool,
                fast_charger_brand text);
            CREATE TEMP TABLE suc_cost_sync_log (charging_process_id int, cost_target numeric);
            CREATE TEMP TABLE suc_cost_sync_skip (charging_process_id int);
            INSERT INTO positions VALUES (1, 44.44, 26.15);
            INSERT INTO charging_processes
                SELECT i, timestamp '2026-05-01' + i * interval '1 hour', '2026-05-02', 10, 9, NULL, 1, NULL, 1
                FROM generate_series(1, 5) i;
            INSERT INTO charges VALUES
                (1, false, '<invalid>'), (1, true, 'Tesla'),   -- Supercharger, first row not ready yet
                (2, true, '<invalid>'),                        -- other DC operator
                (3, false, 'Tesla'),                           -- Tesla AC post
                (4, true, NULL);                               -- 5 has no rows at all
        """)
        got = {r["id"]: r["is_suc"] for r in db.fetch_candidates(conn, None, None)}
    assert got[1] is True
    assert not any(got[i] for i in (2, 3, 4, 5)) and len(got) == 5
