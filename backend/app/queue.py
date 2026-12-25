from app.domain.scheduling import plan

def lock(conn, key):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(key),))

def load(conn, rid):
    """Live jobs per station. Walk-ins never started expire after 2 hours."""
    stations = {}
    for s in conn.execute("SELECT id, capacity FROM kitchen_stations WHERE restaurant_id=%s", (rid,)).fetchall():
        jobs = conn.execute("""
          SELECT j.id, j.order_id, o.requested_ready_at AS due, j.actual_start AS started,
            j.duration_seconds AS seconds, COALESCE(o.created_at, j.planned_start) AS queued_at,
            COALESCE(o.requested_ready_at - make_interval(secs => j.duration_seconds), j.planned_start) AS latest_start
          FROM preparation_jobs j LEFT JOIN orders o ON o.id = j.order_id
          WHERE j.station_id=%s AND j.actual_ready IS NULL AND j.cancelled_at IS NULL
            AND (o.id IS NULL OR o.status <> 'payment_pending' OR o.hold_expires_at > now())
            AND (o.id IS NOT NULL OR j.actual_start IS NOT NULL OR j.planned_start > now() - interval '2 hours')""",
          (s["id"],)).fetchall()
        stations[s["id"]] = (s["capacity"], jobs)
    return stations

def refresh(conn, rid):
    """Recompute estimates and record delays. Caller holds the restaurant lock."""
    now = conn.execute("SELECT now() AS n").fetchone()["n"]
    estimates = {}
    for capacity, jobs in load(conn, rid).values():
        ends = plan(jobs, capacity, now)
        for j in jobs:
            if j["order_id"]:
                estimates[j["order_id"]] = max(ends[j["id"]], estimates.get(j["order_id"], now))
    for oid, eta in estimates.items():
        o = conn.execute("""UPDATE orders SET estimated_ready_at=%s WHERE id=%s
            RETURNING customer_id, requested_ready_at, status""", (eta, oid)).fetchone()
        late = int((eta - o["requested_ready_at"]).total_seconds() // 60)
        if 5 <= late <= 180 and o["status"] != "payment_pending":  # stored now, sent in Phase 7
            conn.execute("""INSERT INTO notifications(user_id,order_id,dedupe_key,body) VALUES (%s,%s,%s,%s)
                ON CONFLICT (dedupe_key) DO NOTHING""", (o["customer_id"], oid, f"{oid}:delay:{late // 5}",
                f"Your order may be delayed by approximately {late} minutes because the restaurant is currently experiencing high demand."))

def record_history(conn, column, ident):
    """Save real cooking times for jobs that were both started and finished (30s+ apart)."""
    conn.execute(f"""INSERT INTO preparation_history(job_id,queue_depth,estimated_seconds,actual_seconds)
        SELECT j.id, (SELECT count(*) FROM preparation_jobs x WHERE x.station_id=j.station_id AND x.id<>j.id
                      AND x.actual_ready IS NULL AND x.cancelled_at IS NULL),
               j.duration_seconds, extract(epoch FROM j.actual_ready - j.actual_start)::int
        FROM preparation_jobs j WHERE j.{column}=%s AND j.actual_ready - j.actual_start >= interval '30 seconds'
        ON CONFLICT DO NOTHING""", (ident,))  # column is a fixed name chosen by our code
