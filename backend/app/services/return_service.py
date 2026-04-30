from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.config import Settings
from backend.app.models import Order, ReturnRequest, ReturnStatusLog


TRACKING_SEQUENCE = ["pickup_scheduled", "picked", "in_transit", "received"]


class ReturnService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def find_by_order(self, db: Session, order: Order) -> ReturnRequest | None:
        statement = (
            select(ReturnRequest)
            .options(joinedload(ReturnRequest.status_logs))
            .where(ReturnRequest.order_id == order.id)
            .order_by(ReturnRequest.created_at.desc())
        )
        return db.scalar(statement)

    def list_returns(self, db: Session, *, status: str | None = None, order_id: str | None = None) -> list[ReturnRequest]:
        statement = select(ReturnRequest).options(joinedload(ReturnRequest.status_logs), joinedload(ReturnRequest.order))
        if status:
            statement = statement.where(ReturnRequest.status == status)
        if order_id:
            statement = statement.join(ReturnRequest.order).where(Order.order_id == order_id)
        statement = statement.order_by(ReturnRequest.updated_at.desc())
        return list(db.scalars(statement).unique().all())

    def evaluate_eligibility(self, order: Order, reason_category: str) -> tuple[bool, str]:
        delivered_days = (datetime.utcnow() - order.delivered_at).days

        if order.status != "delivered":
            return False, "The order has not been delivered yet, so a return cannot be opened."

        if reason_category == "damaged":
            if delivered_days <= 45:
                return True, "Damaged items are eligible for an immediate refund within 45 days of delivery."
            return False, "The damaged-item window has expired after 45 days."

        if reason_category == "wrong_item":
            if delivered_days <= 30 and order.replacement_available:
                return True, "Wrong-item claims are eligible for a replacement when stock is available."
            if delivered_days <= 30:
                return True, "Wrong-item claims are eligible, but replacement stock is unavailable, so a refund will be used."
            return False, "The wrong-item return window has expired after 30 days."

        if reason_category == "change_of_mind":
            if delivered_days <= self.settings.conditional_return_window_days and order.item_condition == "sealed":
                return True, "Change-of-mind returns are allowed within 14 days for sealed products."
            return False, "Change-of-mind returns require a sealed item within 14 days of delivery."

        if delivered_days <= self.settings.allowed_return_window_days:
            return True, "The order is still inside the standard 30-day return window."
        return False, "The standard 30-day return window has expired."

    @staticmethod
    def decide_return_type(reason_category: str, order: Order) -> str:
        if reason_category == "damaged":
            return "refund"
        if reason_category == "wrong_item":
            return "replacement" if order.replacement_available else "refund"
        if reason_category == "change_of_mind":
            return "conditional_return"
        return "refund"

    def create_or_update_return(
        self,
        db: Session,
        *,
        order: Order,
        reason: str,
        reason_category: str,
        eligibility: bool,
        eligibility_reason: str,
        return_type: str,
        pickup_date: str,
        pickup_window: str,
        pickup_address: str,
    ) -> ReturnRequest:
        return_request = self.find_by_order(db, order)
        if return_request is None:
            return_request = ReturnRequest(
                return_id=f"RET-{order.id:04d}",
                order=order,
                user_id=order.user_id,
                reason=reason,
                reason_category=reason_category,
                eligibility=eligibility,
                eligibility_reason=eligibility_reason,
                return_type=return_type,
                status="pickup_scheduled",
                refund_status="pending" if return_type != "replacement" else "not_applicable",
                pickup_date=pickup_date,
                pickup_window=pickup_window,
                pickup_address=pickup_address,
                refund_amount=float(Decimal(order.amount)),
            )
            db.add(return_request)
            db.flush()
            self.log_status(
                db,
                return_request,
                "pickup_scheduled",
                f"Pickup scheduled for {pickup_date} during {pickup_window} at {pickup_address}.",
            )
        else:
            return_request.reason = reason
            return_request.reason_category = reason_category
            return_request.eligibility = eligibility
            return_request.eligibility_reason = eligibility_reason
            return_request.return_type = return_type
            return_request.pickup_date = pickup_date
            return_request.pickup_window = pickup_window
            return_request.pickup_address = pickup_address
            if return_request.status == "initiated":
                return_request.status = "pickup_scheduled"
                self.log_status(
                    db,
                    return_request,
                    "pickup_scheduled",
                    f"Pickup scheduled for {pickup_date} during {pickup_window} at {pickup_address}.",
                )
        db.commit()
        db.refresh(return_request)
        return return_request

    def advance_tracking(self, db: Session, return_request: ReturnRequest) -> ReturnRequest:
        current = return_request.status
        if current not in TRACKING_SEQUENCE:
            db.refresh(return_request)
            return return_request

        current_index = TRACKING_SEQUENCE.index(current)
        if current_index + 1 >= len(TRACKING_SEQUENCE):
            db.refresh(return_request)
            return return_request

        new_status = TRACKING_SEQUENCE[current_index + 1]
        return_request.status = new_status
        messages = {
            "picked": "The carrier has collected the package from the customer.",
            "in_transit": "The package is in transit to the returns processing center.",
            "received": "The warehouse has received and inspected the returned item.",
        }
        self.log_status(db, return_request, new_status, messages[new_status])
        db.commit()
        db.refresh(return_request)
        return return_request

    def process_refund_or_resolution(self, db: Session, return_request: ReturnRequest) -> ReturnRequest:
        if return_request.return_type == "replacement":
            return_request.refund_status = "not_applicable"
            return_request.resolution_notes = "Replacement order approved and forwarded to fulfillment."
        else:
            return_request.refund_status = "processed"
            return_request.resolution_notes = "Refund approved and queued to the original payment method."

        return_request.status = "refund_processed"
        self.log_status(db, return_request, "refund_processed", return_request.resolution_notes)
        db.commit()
        db.refresh(return_request)
        return return_request

    @staticmethod
    def log_status(db: Session, return_request: ReturnRequest, status: str, message: str) -> None:
        db.add(ReturnStatusLog(return_request_id=return_request.id, status=status, message=message))
        db.flush()
