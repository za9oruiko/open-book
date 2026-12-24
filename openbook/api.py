"""The page and the one request behind it."""

import re
from contextlib import asynccontextmanager
from dataclasses import asdict
from importlib.resources import files
from typing import Annotated

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, BeforeValidator, Field

from openbook import assistant, sources, store
from openbook.assistant import Assistant
from openbook.model import Model, ModelError

WEB = files("openbook") / "web"
POLICY = "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"


def one_line(text: object) -> object:
    """Also without the characters that PostgreSQL refuses."""
    return re.sub(r"[\s\0\ud800-\udfff]+", " ", text).strip() if isinstance(text, str) else text


class Question(BaseModel):
    question: Annotated[str, BeforeValidator(one_line), Field(min_length=5, max_length=2000)]


def start() -> tuple[Assistant, Model | None]:
    return assistant.start(), Model.from_env()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.assistant, app.state.model = start()
    yield


app = FastAPI(title="open-book", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(WEB)), name="static")


@app.middleware("http")
async def headers(request: Request, call_next):
    reply = await call_next(request)
    if not request.url.path.startswith("/docs"):
        reply.headers["Content-Security-Policy"] = POLICY
    reply.headers["X-Content-Type-Options"] = "nosniff"
    return reply


@app.exception_handler(ModelError)
def model_failed(request: Request, error: ModelError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=502)


@app.get("/")
def page() -> FileResponse:
    return FileResponse(str(WEB / "index.html"))


@app.get("/health")
def health(request: Request) -> dict:
    state = request.app.state
    with state.assistant.db.connection() as db:
        passages = store.size(db, state.assistant.edition)
    return {
        "edition": state.assistant.edition,
        "passages": passages,
        "model": state.model and state.model.name,
    }


@app.post("/ask")
def ask(asked: Question, request: Request) -> dict:
    state = request.app.state
    reply = state.assistant.ask(state.model, asked.question)
    return {
        "status": reply.status,
        "text": reply.text,
        "reason": reply.reason,
        "choices": reply.choices,
        "rules": [{**asdict(proof), "link": sources.link(proof.page)} for proof in reply.rules],
    }
