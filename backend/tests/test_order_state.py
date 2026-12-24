import pytest
from app.domain.order_state import InvalidTransition, check_transition

def test_happy_path():
    steps = [("payment_pending","awaiting_acceptance","system"),
             ("awaiting_acceptance","accepted","restaurant"),
             ("accepted","scheduled","system"), ("scheduled","preparing","restaurant"),
             ("preparing","ready","restaurant"), ("ready","completed","restaurant")]
    for step in steps:
        check_transition(*step)

@pytest.mark.parametrize("step", [
    ("payment_pending","awaiting_acceptance","customer"),
    ("preparing","cancelled","customer"),
    ("completed","preparing","restaurant"),
    ("refunded","refund_pending","system")])
def test_blocked(step):
    with pytest.raises(InvalidTransition):
        check_transition(*step)
