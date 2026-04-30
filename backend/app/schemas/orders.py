from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: str
    user_id: int
    product_name: str
    sku: str
    quantity: int
    amount: float
    currency: str
    status: str
    delivered_at: datetime
    delivery_address: str
    item_condition: str
    replacement_available: bool
