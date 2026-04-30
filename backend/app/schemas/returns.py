from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReturnStatusLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    message: str
    created_at: datetime


class ReturnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    return_id: str
    order_id: int
    order_public_id: str | None = None
    user_id: int
    reason: str
    reason_category: str
    eligibility: bool
    eligibility_reason: str
    return_type: str
    status: str
    refund_status: str
    pickup_date: str | None
    pickup_window: str | None
    pickup_address: str | None
    resolution_notes: str | None
    escalated_to_human: bool
    refund_amount: float | None
    created_at: datetime
    updated_at: datetime
    status_logs: list[ReturnStatusLogRead]
