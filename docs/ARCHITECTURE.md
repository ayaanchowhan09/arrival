# Arrival: Phase 1 architecture

## Shape
One FastAPI application (modular monolith) + PostgreSQL + one worker process.
Flutter app and web dashboard call the API. Supabase Auth issues JWTs; the API verifies them
and reads roles from our tables, never from client input.

    app/modules/{auth,restaurants,menu,orders,scheduling,payments,notifications,pos}
    app/domain/   pure rules (no I/O), unit tested

## Scheduling (built in Phase 4)
- Each kitchen station has `capacity` parallel slots. Each order line creates preparation jobs.
- Jobs from Arrival and offline orders share one queue, so both consume capacity.
- Simulate each station forward: running jobs, then queued jobs by planned start.
- Duration = base_prep_seconds x ceil(quantity / batch_size).
- For requested time T, plan the latest start that still finishes by T. If none, offer the earliest feasible time.
- Checkout holds capacity until `hold_expires_at`, under a per-restaurant advisory lock,
  so two customers cannot take the same slot.
- Recompute on every queue change. Only `estimated_ready_at` moves; `requested_ready_at` is immutable.

## Delays
If the estimate exceeds the requested time by 5+ minutes, notify once, and again only if it grows by 5+ more.
The customer may keep the order or cancel with a full refund while preparation has not started.

## Payments
The order becomes `awaiting_acceptance` only after a verified signature or webhook.
Webhooks are deduplicated by event ID; client retries by idempotency key.
A payment arriving after expiry goes cancelled -> refund_pending.

## POS
One adapter interface: `parse_event(payload) -> OfflineOrder`. Events are unique per
(restaurant, source, external_id). Manual entry is just another source. Credentials are
encrypted by the app before storage. No vendor API has been verified yet.

## Isolation
Every tenant row carries restaurant_id; composite foreign keys block cross-restaurant links.
The API must also filter by the caller's restaurant membership.
