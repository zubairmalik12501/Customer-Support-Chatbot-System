import re
from collections.abc import Callable

from backend.app.database.session import SessionLocal
from backend.app.graph.state import ReturnGraphState
from backend.app.services.openai_service import OpenAIService
from backend.app.services.order_service import OrderService
from backend.app.services.response_builder import build_order_summary, build_return_summary
from backend.app.services.return_service import TRACKING_SEQUENCE, ReturnService


def build_nodes(
    llm: OpenAIService,
    order_service: OrderService,
    return_service: ReturnService,
) -> dict[str, Callable[[ReturnGraphState], ReturnGraphState]]:
    def detect_intent(state: ReturnGraphState) -> ReturnGraphState:
        message = state.get("user_message", "")
        state["response"] = ""
        state.setdefault("session_notes", [])

        if state.get("order_verified") and not state.get("return_reason"):
            state["intent"] = "return_request"
        elif state.get("eligibility") and not all((state.get("pickup_details") or {}).values()):
            state["intent"] = "return_request"
        elif state.get("return_status") and any(term in message.lower() for term in ["status", "track", "update", "refund"]):
            state["intent"] = "return_status"
        elif re.search(r"\b20\d{2}-\d{2}-\d{2}\b", message) or any(
            slot in message for slot in ["09:00-12:00", "12:00-15:00", "15:00-18:00"]
        ):
            state["intent"] = "return_request"
        else:
            state["intent"] = llm.classify_intent(message)

        if not state.get("order_id"):
            extracted = llm.extract_order_id(message)
            if extracted:
                state["order_id"] = extracted

        state["session_notes"].append(f"Intent classified as {state['intent']}.")
        if "complete" in message.lower() or "finish" in message.lower():
            state["tracking_iterations_remaining"] = 5
            state["complete_after_refund"] = True
        elif state["intent"] in {"return_status", "refund_query"}:
            state["tracking_iterations_remaining"] = 1
        return state

    def handle_non_return(state: ReturnGraphState) -> ReturnGraphState:
        fallback = (
            "I can help with product returns, replacements, pickup scheduling, and refund tracking. "
            "Please share your order ID in the format ORD-1001 and tell me what went wrong."
        )
        state["response"] = llm.compose_response(
            customer_message=state.get("user_message", ""),
            context_lines=["Customer is outside the returns flow.", "Redirect them to the returns workflow."],
            fallback=fallback,
        )
        return state

    def collect_order_id(state: ReturnGraphState) -> ReturnGraphState:
        if state.get("order_id"):
            return state
        state["response"] = "Please share your order ID in the format `ORD-1001` so I can verify the purchase."
        return state

    def verify_order(state: ReturnGraphState) -> ReturnGraphState:
        order_id = state.get("order_id")
        if not order_id:
            return state

        with SessionLocal() as db:
            order = order_service.get_order_by_public_id(db, order_id)
            existing_return = return_service.find_by_order(db, order) if order else None

        if not order:
            state["order_verified"] = False
            state["ask_human"] = True
            state["response"] = (
                f"I couldn't find order `{order_id}` in our system. Please double-check the ID. "
                "If you still need help, I can escalate this to a human support specialist."
            )
            return state

        state["order_verified"] = True
        state["user_id"] = order.user_id
        state["order_db_id"] = order.id
        state["session_notes"].append(build_order_summary(order))

        if existing_return:
            state["return_id"] = existing_return.return_id
            state["return_status"] = existing_return.status
            state["refund_status"] = existing_return.refund_status
            state["track_existing_return"] = True
            state["session_notes"].append(build_return_summary(existing_return))
        return state

    def collect_return_reason(state: ReturnGraphState) -> ReturnGraphState:
        message = state.get("user_message", "")
        category = state.get("reason_category") or llm.detect_reason_category(message)
        if category and category != "other":
            state["reason_category"] = category
            state["return_reason"] = message
            return state
        if state.get("return_reason"):
            return state
        state["response"] = (
            "What is the reason for the return? I can process damaged items, wrong items, "
            "and change-of-mind requests."
        )
        return state

    def check_eligibility(state: ReturnGraphState) -> ReturnGraphState:
        if not state.get("order_db_id") or not state.get("reason_category"):
            return state
        with SessionLocal() as db:
            order = order_service.get_order_by_public_id(db, state["order_id"])
        if not order:
            return state

        eligibility, reason = return_service.evaluate_eligibility(order, state["reason_category"])
        state["eligibility"] = eligibility
        state["eligibility_reason"] = reason
        state["session_notes"].append(reason)
        if not eligibility:
            state["ask_human"] = True
            state["response"] = llm.compose_response(
                customer_message=state.get("user_message", ""),
                context_lines=[
                    build_order_summary(order),
                    f"Eligibility result: not eligible. Reason: {reason}",
                    "Offer a human escalation path.",
                ],
                fallback=f"Thanks for the details. This return is not eligible under policy: {reason}",
            )
        return state

    def decide_return_type(state: ReturnGraphState) -> ReturnGraphState:
        if not state.get("order_db_id") or not state.get("reason_category"):
            return state
        with SessionLocal() as db:
            order = order_service.get_order_by_public_id(db, state["order_id"])
        if not order:
            return state
        state["return_type"] = return_service.decide_return_type(state["reason_category"], order)
        state["session_notes"].append(f"Return type selected: {state['return_type']}.")
        return state

    def schedule_pickup(state: ReturnGraphState) -> ReturnGraphState:
        pickup_details = state.get("pickup_details") or {}
        message = state.get("user_message", "")
        pickup_details.setdefault("address", None)
        pickup_details.setdefault("date", None)
        pickup_details.setdefault("time_window", None)

        date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", message)
        if date_match:
            pickup_details["date"] = date_match.group(1)

        for option in ["09:00-12:00", "12:00-15:00", "15:00-18:00"]:
            if option in message:
                pickup_details["time_window"] = option

        address_match = re.search(r"address:\s*(.+)$", message, re.IGNORECASE)
        if address_match:
            pickup_details["address"] = address_match.group(1).strip()

        with SessionLocal() as db:
            order = order_service.get_order_by_public_id(db, state["order_id"]) if state.get("order_id") else None
        if order and not pickup_details["address"]:
            pickup_details["address"] = order.delivery_address

        state["pickup_details"] = pickup_details
        if all(pickup_details.values()):
            return state

        state["response"] = (
            "Please share your preferred pickup date in `YYYY-MM-DD` format and one time window: "
            "`09:00-12:00`, `12:00-15:00`, or `15:00-18:00`. "
            "If the pickup address is different, add `Address: your full address`."
        )
        return state

    def create_return(state: ReturnGraphState) -> ReturnGraphState:
        if not state.get("eligibility") or not state.get("return_type"):
            return state
        pickup = state.get("pickup_details") or {}
        if not all([pickup.get("date"), pickup.get("time_window"), pickup.get("address")]):
            return state

        with SessionLocal() as db:
            order = order_service.get_order_by_public_id(db, state["order_id"])
            if not order:
                return state
            return_request = return_service.create_or_update_return(
                db,
                order=order,
                reason=state["return_reason"] or state["user_message"],
                reason_category=state["reason_category"],
                eligibility=bool(state["eligibility"]),
                eligibility_reason=state["eligibility_reason"] or "",
                return_type=state["return_type"],
                pickup_date=pickup["date"],
                pickup_window=pickup["time_window"],
                pickup_address=pickup["address"],
            )
            order_summary = build_order_summary(order)

        state["return_id"] = return_request.return_id
        state["return_status"] = return_request.status
        state["refund_status"] = return_request.refund_status
        state["response"] = llm.compose_response(
            customer_message=state.get("user_message", ""),
            context_lines=[
                order_summary,
                f"Eligibility: {state['eligibility_reason']}",
                f"Return type: {return_request.return_type}",
                f"Pickup scheduled for {return_request.pickup_date} {return_request.pickup_window}",
                f"Return ID: {return_request.return_id}",
            ],
            fallback=(
                f"Your return has been created as `{return_request.return_id}`. "
                f"I scheduled pickup for {return_request.pickup_date} during {return_request.pickup_window}. "
                "You can ask me for a status update anytime."
            ),
        )
        return state

    def track_return_status(state: ReturnGraphState) -> ReturnGraphState:
        if not state.get("order_id"):
            return state
        with SessionLocal() as db:
            order = order_service.get_order_by_public_id(db, state["order_id"])
            if not order:
                return state
            return_request = return_service.find_by_order(db, order)
            if not return_request:
                state["response"] = (
                    "I couldn't find an open return for that order yet. "
                    "If you'd like, I can start a new return request now."
                )
                return state

            if return_request.status in TRACKING_SEQUENCE and state.get("tracking_iterations_remaining", 0) > 0:
                return_request = return_service.advance_tracking(db, return_request)
                state["tracking_iterations_remaining"] = max(state.get("tracking_iterations_remaining", 0) - 1, 0)

        state["return_id"] = return_request.return_id
        state["return_status"] = return_request.status
        state["refund_status"] = return_request.refund_status
        state["response"] = build_return_summary(return_request)
        return state

    def process_refund(state: ReturnGraphState) -> ReturnGraphState:
        if not state.get("order_id"):
            return state
        with SessionLocal() as db:
            order = order_service.get_order_by_public_id(db, state["order_id"])
            if not order:
                return state
            return_request = return_service.find_by_order(db, order)
            if not return_request:
                return state
            if return_request.status == "received":
                return_request = return_service.process_refund_or_resolution(db, return_request)

        state["return_status"] = return_request.status
        state["refund_status"] = return_request.refund_status
        state["response"] = llm.compose_response(
            customer_message=state.get("user_message", ""),
            context_lines=[
                build_return_summary(return_request),
                f"Resolution notes: {return_request.resolution_notes}",
            ],
            fallback=(
                f"Return `{return_request.return_id}` is now `{return_request.status}`. "
                f"Refund status: {return_request.refund_status}."
            ),
        )
        return state

    def complete_return(state: ReturnGraphState) -> ReturnGraphState:
        return_id = state.get("return_id") or "your return"
        resolution = (
            "replacement is approved" if state.get("refund_status") == "not_applicable" else "refund has been processed"
        )
        state["response"] = (
            f"{return_id} is complete. The package has been received and the {resolution}. "
            "If you need anything else, I can connect you to a human agent."
        )
        return state

    def escalate_to_human(state: ReturnGraphState) -> ReturnGraphState:
        state["response"] = (
            state.get("response")
            or "I'm escalating this case to a human support specialist because I couldn't resolve it automatically."
        )
        state["ask_human"] = True
        return state

    return {
        "detect_intent": detect_intent,
        "handle_non_return": handle_non_return,
        "collect_order_id": collect_order_id,
        "verify_order": verify_order,
        "collect_return_reason": collect_return_reason,
        "check_eligibility": check_eligibility,
        "decide_return_type": decide_return_type,
        "schedule_pickup": schedule_pickup,
        "create_return": create_return,
        "track_return_status": track_return_status,
        "process_refund": process_refund,
        "complete_return": complete_return,
        "escalate_to_human": escalate_to_human,
    }
