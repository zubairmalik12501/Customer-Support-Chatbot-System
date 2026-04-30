from typing import Any, TypedDict


class ReturnGraphState(TypedDict, total=False):
    user_id: int | None
    user_message: str
    intent: str
    order_id: str | None
    order_db_id: int | None
    return_reason: str | None
    reason_category: str | None
    eligibility: bool | None
    eligibility_reason: str | None
    return_type: str | None
    return_status: str | None
    pickup_details: dict[str, Any]
    refund_status: str | None
    response: str
    return_id: str | None
    ask_human: bool
    order_verified: bool
    tracking_iterations_remaining: int
    track_existing_return: bool
    complete_after_refund: bool
    session_notes: list[str]
