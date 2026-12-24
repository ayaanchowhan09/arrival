"""Deterministic queue over one station's parallel slots."""
from datetime import timedelta

def plan(jobs, capacity, now):
    """jobs: dicts with id, started, seconds, latest_start. Returns {id: ready time}."""
    slots, ready = [now] * capacity, {}
    for j in sorted(jobs, key=lambda j: (j["started"] is None, j["latest_start"], j.get("queued_at"), str(j["id"]))):
        i = slots.index(min(slots))
        length = timedelta(seconds=j["seconds"])
        if j["started"]:
            end = max(now, j["started"] + length)
        else:
            end = max(slots[i], j["latest_start"]) + length
        slots[i] = ready[j["id"]] = end
    return ready

SLACK = timedelta(seconds=60)

def earliest_ready(stations, new, requested, now):
    """stations: {id: (capacity, jobs)}; new: [(station_id, seconds)].
    First time >= requested at which the new order fits without making an on-time order late."""
    far = now + timedelta(days=3650)
    before = {s: plan(jobs, cap, now) for s, (cap, jobs) in stations.items()}
    t = max([requested] + [now + timedelta(seconds=sec) for _, sec in new])
    for _ in range(1440):
        ok = True
        for s in {s for s, _ in new}:
            cap, jobs = stations[s]
            extra = [{"id": f"new{i}", "started": None, "seconds": sec, "queued_at": far,
                      "latest_start": t - timedelta(seconds=sec)} for i, (sid, sec) in enumerate(new) if sid == s]
            after = plan(jobs + extra, cap, now)
            ok &= all(after[e["id"]] <= t + SLACK for e in extra)
            ok &= all(after[j["id"]] <= max(before[s][j["id"]], j["due"]) + SLACK for j in jobs if j.get("due"))
        if ok:
            return t
        t += timedelta(minutes=1)
    return None
