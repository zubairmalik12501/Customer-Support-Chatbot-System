from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from backend.app.graph.state import ReturnGraphState
from backend.app.nodes.return_flow import build_nodes
from backend.app.services.openai_service import OpenAIService
from backend.app.services.order_service import OrderService
from backend.app.services.return_service import ReturnService


def build_graph(*, checkpointer: SqliteSaver, llm: OpenAIService, order_service: OrderService, return_service: ReturnService):
    workflow = StateGraph(ReturnGraphState)
    nodes = build_nodes(llm=llm, order_service=order_service, return_service=return_service)

    for name, node in nodes.items():
        workflow.add_node(name, node)

    workflow.add_edge(START, "detect_intent")

    workflow.add_conditional_edges(
        "detect_intent",
        lambda state: "handle_non_return"
        if state.get("intent") == "general_support"
        else "collect_order_id",
        {
            "handle_non_return": "handle_non_return",
            "collect_order_id": "collect_order_id",
        },
    )

    workflow.add_conditional_edges(
        "collect_order_id",
        lambda state: END if state.get("response") else "verify_order",
        {END: END, "verify_order": "verify_order"},
    )

    workflow.add_conditional_edges(
        "verify_order",
        lambda state: "escalate_to_human"
        if state.get("ask_human") and not state.get("order_verified")
        else (
            "track_return_status"
            if state.get("track_existing_return") and state.get("intent") in {"return_status", "refund_query"}
            else "collect_return_reason"
        ),
        {
            "escalate_to_human": "escalate_to_human",
            "track_return_status": "track_return_status",
            "collect_return_reason": "collect_return_reason",
        },
    )

    workflow.add_conditional_edges(
        "collect_return_reason",
        lambda state: END if state.get("response") else "check_eligibility",
        {END: END, "check_eligibility": "check_eligibility"},
    )

    workflow.add_conditional_edges(
        "check_eligibility",
        lambda state: "escalate_to_human" if state.get("ask_human") else "decide_return_type",
        {"escalate_to_human": "escalate_to_human", "decide_return_type": "decide_return_type"},
    )

    workflow.add_edge("decide_return_type", "schedule_pickup")

    workflow.add_conditional_edges(
        "schedule_pickup",
        lambda state: END if state.get("response") else "create_return",
        {END: END, "create_return": "create_return"},
    )

    workflow.add_edge("create_return", END)

    workflow.add_conditional_edges(
        "track_return_status",
        lambda state: (
            "track_return_status"
            if state.get("return_status") in {"pickup_scheduled", "picked", "in_transit"}
            and state.get("tracking_iterations_remaining", 0) > 0
            else ("process_refund" if state.get("return_status") == "received" else END)
        ),
        {
            "track_return_status": "track_return_status",
            "process_refund": "process_refund",
            END: END,
        },
    )

    workflow.add_conditional_edges(
        "process_refund",
        lambda state: "complete_return" if state.get("return_status") == "refund_processed" else END,
        {"complete_return": "complete_return", END: END},
    )

    workflow.add_edge("complete_return", END)
    workflow.add_edge("handle_non_return", END)
    workflow.add_edge("escalate_to_human", END)

    return workflow.compile(checkpointer=checkpointer)
