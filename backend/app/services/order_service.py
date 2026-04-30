from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import Order


class OrderService:
    def get_order_by_public_id(self, db: Session, order_id: str) -> Order | None:
        statement = select(Order).where(Order.order_id == order_id)
        return db.scalar(statement)

    def list_orders(self, db: Session) -> list[Order]:
        statement = select(Order).order_by(Order.delivered_at.desc())
        return list(db.scalars(statement).all())
