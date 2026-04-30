from backend.app.models import Order, ReturnRequest


def build_order_summary(order: Order) -> str:
    return (
        f"Order {order.order_id} contains {order.product_name} "
        f"for {order.amount} {order.currency} and was delivered on {order.delivered_at.date()}."
    )


def build_return_summary(return_request: ReturnRequest) -> str:
    return (
        f"Return {return_request.return_id} is currently {return_request.status}. "
        f"Type: {return_request.return_type}. Refund status: {return_request.refund_status}."
    )
