"""What a technician may see and change (spec section 6)."""
from .auth import User
from .db import fetch_one
from .errors import ApiError


def is_on_order(technician_id: int, order_id: int) -> bool:
    return fetch_one(
        """SELECT 1 AS ok FROM ServiceOrder o WHERE o.order_id = %s AND (o.lead_technician_id = %s
             OR EXISTS (SELECT 1 FROM OrderLabor l WHERE l.order_id = o.order_id AND l.technician_id = %s))""",
        (order_id, technician_id, technician_id)) is not None


def check_can_read(user: User, order_id: int) -> None:
    if user.role == "technician" and not is_on_order(user.technician_id or 0, order_id):
        raise ApiError(403, "FORBIDDEN", "This order is not assigned to you.")


def check_is_lead(user: User, order: dict) -> None:
    """Technicians change only orders they lead; other roles pass."""
    if user.role == "technician" and order["lead_technician_id"] != user.technician_id:
        raise ApiError(403, "FORBIDDEN", "Only the lead technician can change this order.")
