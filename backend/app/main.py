from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.routes import build_router
from backend.app.config import BASE_DIR, get_settings
from backend.app.database.base import Base
from backend.app.database.seed import seed_database
from backend.app.database.session import SessionLocal, engine
from backend.app.services.chat_orchestrator import ChatOrchestrator
from backend.app.services.order_service import OrderService
from backend.app.services.return_service import ReturnService
from backend.app.utils.logging import configure_logging


settings = get_settings()
chat_orchestrator = ChatOrchestrator(settings)
order_service = OrderService()
return_service = ReturnService(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db, settings)
    yield
    chat_orchestrator.close()


app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

frontend_src = BASE_DIR / "frontend" / "src"
frontend_index = BASE_DIR / "frontend" / "public" / "index.html"
app.mount("/assets", StaticFiles(directory=str(frontend_src)), name="assets")
app.include_router(build_router(chat_orchestrator, order_service, return_service), prefix=settings.api_prefix)


@app.get("/", include_in_schema=False)
def serve_frontend() -> FileResponse:
    return FileResponse(frontend_index)
