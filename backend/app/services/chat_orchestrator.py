import sqlite3
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver

from backend.app.config import Settings
from backend.app.graph.builder import build_graph
from backend.app.services.openai_service import OpenAIService
from backend.app.services.order_service import OrderService
from backend.app.services.return_service import ReturnService


class ChatOrchestrator:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.llm = OpenAIService(settings)
        self.order_service = OrderService()
        self.return_service = ReturnService(settings)
        self.conn = sqlite3.connect(settings.graph_checkpointer_path, check_same_thread=False)
        self.checkpointer = SqliteSaver(self.conn)
        if hasattr(self.checkpointer, "setup"):
            self.checkpointer.setup()
        self.graph = build_graph(
            checkpointer=self.checkpointer,
            llm=self.llm,
            order_service=self.order_service,
            return_service=self.return_service,
        )

    def close(self) -> None:
        if hasattr(self, "conn"):
            self.conn.close()

    def chat(self, *, session_id: str, message: str, user_id: int | None = None) -> dict[str, Any]:
        payload = {
            "user_message": message,
            "user_id": user_id,
            "pickup_details": {},
            "ask_human": False,
            "order_verified": False,
            "tracking_iterations_remaining": 0,
            "track_existing_return": False,
            "complete_after_refund": False,
            "session_notes": [],
            "response": "",
        }
        config = {"configurable": {"thread_id": session_id}}
        result = self.graph.invoke(payload, config=config)
        response = result.get("response") or "I'm here to help with returns. Please share your order ID."
        return {"message": response, "state": result}
