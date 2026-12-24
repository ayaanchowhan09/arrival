"""Allowed order transitions and who may perform them. Pure logic, no I/O."""
S, C, R = "system", "customer", "restaurant"

TRANSITIONS: dict[tuple[str, str], set[str]] = {
    ("payment_pending", "awaiting_acceptance"): {S},
    ("payment_pending", "cancelled"): {S, C},
    ("awaiting_acceptance", "accepted"): {R},
    ("awaiting_acceptance", "rejected"): {R, S},
    ("awaiting_acceptance", "cancelled"): {C},
    ("accepted", "scheduled"): {S},
    ("accepted", "cancelled"): {C, R},
    ("scheduled", "preparing"): {R},
    ("scheduled", "cancelled"): {C, R},
    ("preparing", "ready"): {R},
    ("preparing", "cancelled"): {R},
    ("ready", "completed"): {R},
    ("rejected", "refund_pending"): {S},
    ("cancelled", "refund_pending"): {S},
    ("refund_pending", "refunded"): {S},
}

class InvalidTransition(Exception):
    pass

def check_transition(current: str, new: str, actor: str) -> None:
    if actor not in TRANSITIONS.get((current, new), set()):
        raise InvalidTransition(f"{actor} cannot move order {current} -> {new}")
