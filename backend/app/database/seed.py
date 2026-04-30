from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.config import Settings
from backend.app.models import Order, User


def seed_database(db: Session, settings: Settings) -> None:
    if db.query(User).count() > 0:
        return

    users = [
        User(full_name="Sarah Khan", email="sarah@example.com", phone="+92-300-1111111"),
        User(full_name="Michael Reed", email="michael@example.com", phone="+1-415-555-0111"),
    ]
    db.add_all(users)
    db.flush()

    orders = [
        Order(
            order_id="ORD-1001",
            user_id=users[0].id,
            product_name="NovaSound Wireless Headphones",
            sku="NS-WH-01",
            quantity=1,
            amount=129.99,
            currency=settings.default_currency,
            status="delivered",
            delivered_at=datetime.utcnow() - timedelta(days=5),
            delivery_address="House 18, Block C, Gulshan-e-Iqbal, Karachi",
            item_condition="opened",
            replacement_available=True,
        ),
        Order(
            order_id="ORD-1002",
            user_id=users[1].id,
            product_name="AeroFit Smartwatch",
            sku="AF-SW-03",
            quantity=1,
            amount=249.00,
            currency=settings.default_currency,
            status="delivered",
            delivered_at=datetime.utcnow() - timedelta(days=10),
            delivery_address="221B Pine Street, San Francisco, CA",
            item_condition="sealed",
            replacement_available=False,
        ),
        Order(
            order_id="ORD-1003",
            user_id=users[0].id,
            product_name="LumaDesk LED Monitor Lamp",
            sku="LD-LAMP-09",
            quantity=1,
            amount=59.50,
            currency=settings.default_currency,
            status="delivered",
            delivered_at=datetime.utcnow() - timedelta(days=40),
            delivery_address="House 18, Block C, Gulshan-e-Iqbal, Karachi",
            item_condition="sealed",
            replacement_available=True,
        ),
    ]
    db.add_all(orders)
    db.commit()
