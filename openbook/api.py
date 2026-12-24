"""The page and the one request behind it."""

import re
from contextlib import asynccontextmanager
from dataclasses import asdict
from importlib.resources import files

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from openbook import sources, store
from openbook.assistant import Assistant
from openbook.embed import Embedder
from openbook.model import Model, ModelError

WEB = files("openbook") / "web"
POLICY = "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"


class Question(BaseModel):
    question: str = Field(min_length=5, max_length=1000)


def start() -> tuple[Assistant, Model | None]:
    return Assistant(store.connect(), Embedder(), sources.EDITION), Model.from_env()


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
    if not passages:
        raise HTTPException(503, "The rules are not loaded yet.")
    return {
        "edition": state.assistant.edition,
        "passages": passages,
        "model": state.model and state.model.name,
    }


@app.post("/ask")
def ask(asked: Question, request: Request) -> dict:
    state = request.app.state
    reply = state.assistant.ask(state.model, re.sub(r"\s+", " ", asked.question).strip())
    return {
        "status": reply.status,
        "text": reply.text,
        "reason": reply.reason,
        "choices": reply.choices,
        "rules": [{**asdict(proof), "link": sources.link(proof.page)} for proof in reply.rules],
    }
