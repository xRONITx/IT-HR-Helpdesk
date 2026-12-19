from contextlib import asynccontextmanager
from pathlib import Path
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent import handle_question
from app.guardrails import screen_input
from app.rag import PolicyStore

store = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global store
    store = PolicyStore()
    store.index()
    yield


app = FastAPI(title="PeopleDesk HR & IT Helpdesk", version="1.0.0", lifespan=lifespan)
STATIC = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


@app.get("/")
async def home():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "peopledesk"}


@app.post("/api/chat")
async def chat(payload: ChatRequest):
    refusal = screen_input(payload.message)
    if refusal:
        from app.guardrails import redact_pii
        return {"answer": redact_pii(refusal), "sources": [], "guardrail": True}
    result = await handle_question(payload.message, store)
    result["guardrail"] = False
    return result
