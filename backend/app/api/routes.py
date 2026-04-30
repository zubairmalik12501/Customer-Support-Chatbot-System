from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.config import BASE_DIR
from backend.app.database.session import get_db
from backend.app.schemas.chat import ChatRequest, ChatResponse
from backend.app.schemas.orders import OrderRead
from backend.app.schemas.returns import ReturnRead
from backend.app.services.chat_orchestrator import ChatOrchestrator
from backend.app.services.order_service import OrderService
from backend.app.services.return_service import ReturnService


def build_router(chat_orchestrator: ChatOrchestrator, order_service: OrderService, return_service: ReturnService) -> APIRouter:
    router = APIRouter()
    frontend_index = BASE_DIR / "frontend" / "public" / "index.html"

    @router.get("/", include_in_schema=False)
    def root() -> FileResponse:
        return FileResponse(frontend_index)

    @router.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        result = chat_orchestrator.chat(session_id=request.session_id, message=request.message, user_id=request.user_id)
        return ChatResponse(session_id=request.session_id, message=result["message"], state=result["state"])

    @router.get("/orders", response_model=list[OrderRead])
    def list_orders(db: Session = Depends(get_db)) -> list[OrderRead]:
        return order_service.list_orders(db)

    @router.get("/returns", response_model=list[ReturnRead])
    def list_returns(
        status: str | None = Query(default=None),
        order_id: str | None = Query(default=None),
        db: Session = Depends(get_db),
    ) -> list[ReturnRead]:
        returns = return_service.list_returns(db, status=status, order_id=order_id)
        return [
            ReturnRead(
                id=item.id,
                return_id=item.return_id,
                order_id=item.order_id,
                order_public_id=item.order.order_id if item.order else None,
                user_id=item.user_id,
                reason=item.reason,
                reason_category=item.reason_category,
                eligibility=item.eligibility,
                eligibility_reason=item.eligibility_reason,
                return_type=item.return_type,
                status=item.status,
                refund_status=item.refund_status,
                pickup_date=item.pickup_date,
                pickup_window=item.pickup_window,
                pickup_address=item.pickup_address,
                resolution_notes=item.resolution_notes,
                escalated_to_human=item.escalated_to_human,
                refund_amount=item.refund_amount,
                created_at=item.created_at,
                updated_at=item.updated_at,
                status_logs=item.status_logs,
            )
            for item in returns
        ]

    @router.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return router
