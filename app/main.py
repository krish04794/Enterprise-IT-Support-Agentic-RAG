from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.routes import router as api_router
from app.core.config import BASE_DIR, get_settings
from app.core.logging import get_logger, setup_logging
from app.services.audit import get_audit_logger

settings = get_settings()
setup_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.sample_kb_dir).mkdir(parents=True, exist_ok=True)
    get_audit_logger()
    logger.info(
        "Started %s (env=%s, model=%s, index=%s/%s)",
        settings.app_name,
        settings.app_env,
        settings.openai_model,
        settings.pinecone_index_name,
        settings.pinecone_namespace,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    description=(
        "Enterprise IT Support Agentic RAG Copilot powered by "
        "LangGraph, FastAPI, OpenAI, Pinecone, and Tavily."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

static_dir = BASE_DIR / "static"
templates_dir = BASE_DIR / "templates"
static_dir.mkdir(parents=True, exist_ok=True)
templates_dir.mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
templates = Jinja2Templates(directory=str(templates_dir))

app.include_router(api_router)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"app_name": settings.app_name},
    )
