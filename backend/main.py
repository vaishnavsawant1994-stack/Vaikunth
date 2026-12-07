"""Vaikunth local chat API. No conversation data is saved on the server."""
import os
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from backend import ai_setup, voice, gemini_live, vision
from pydantic import BaseModel, Field, field_validator

app = FastAPI(title="Vaikunth Chat", version="0.4.0")
MODEL = os.getenv("VAIKUNTH_MODEL", "qwen2.5:3b")
OLLAMA_URL = os.getenv("VAIKUNTH_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
SYSTEM = "You are Vaikunth, a helpful personal AI assistant. Be clear, practical and honest. Do not claim to have performed actions or accessed data unless actually available."

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)

    @field_validator("content")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value

class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=40)

    @field_validator("messages")
    @classmethod
    def last_user(cls, messages: list[Message]) -> list[Message]:
        if messages[-1].role != "user":
            raise ValueError("Last message must be from the user")
        if sum(len(m.content) for m in messages) > 80000:
            raise ValueError("Conversation too long; start a new chat")
        return messages

async def ollama_request(method: str, path: str, **kwargs):
    async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=3), trust_env=False) as client:
        response = await client.request(method, f"{OLLAMA_URL}{path}", **kwargs)
        response.raise_for_status()
        return response.json()

@app.get("/api/health")
async def health(request: Request):
    voice.guard(request)
    selected=ai_setup.selection()
    if selected.provider!="local":
        ready=bool(selected.cloud_allowed and ai_setup.credential(selected.provider))
        return {"ready":ready,"model":selected.model,"provider":selected.provider,"detail":"Cloud credential configured; inference not yet verified." if ready else "Connect cloud provider first."}
    model=selected.model
    try:
        data = await ollama_request("GET", "/api/tags", timeout=4)
        installed = {m.get("name") or m.get("model") for m in data.get("models", [])}
        ready = model in installed or f"{model}:latest" in installed
        detail = "Local model is ready." if ready else f"Model missing. Run: ollama pull {model}"
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        ready, detail = False, "Ollama is not reachable. Start Ollama and check again."
    return {"ready": ready, "model": model, "provider":"local", "detail": detail}

@app.post("/api/chat")
async def chat(request: ChatRequest, http_request: Request):
    voice.guard(http_request)
    selected=ai_setup.selection(); model=selected.model
    if selected.provider!="local":
        return {"reply":await ai_setup.cloud_chat(selected,[m.model_dump() for m in request.messages],SYSTEM),"model":model}
    payload = {"model": model, "stream": False, "messages": [{"role": "system", "content": SYSTEM}] + [m.model_dump() for m in request.messages]}
    try:
        data = await ollama_request("POST", "/api/chat", json=payload)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "The local model took too long to respond. Try again.") from exc
    except httpx.HTTPStatusError as exc:
        detail = f"Model not available. Run: ollama pull {model}" if exc.response.status_code == 404 else "The local model could not answer. Check Ollama."
        raise HTTPException(503, detail) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "Cannot reach Ollama. Start the local AI service and retry.") from exc
    reply = data.get("message", {}).get("content") if isinstance(data, dict) and isinstance(data.get("message"), dict) else None
    if not isinstance(reply, str) or not reply.strip():
        raise HTTPException(502, "The local AI model returned no response.")
    return {"reply": reply, "model": model}

from backend.voice import router as voice_router
app.include_router(voice_router)
app.include_router(ai_setup.router)
app.include_router(vision.router)

from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse

@app.middleware("http")
async def vision_upload_gate(request: Request, call_next):
    if request.url.path == "/api/vision/analyze":
        try:
            voice.guard(request)
            length=int(request.headers.get("content-length", "-1"))
            if length<0:return JSONResponse(status_code=411,content={"detail":"Content-Length is required for visual uploads."})
            if length>vision.MAX_UPLOAD+65536:return JSONResponse(status_code=413,content={"detail":"Visual upload is too large."})
        except HTTPException as e:return JSONResponse(status_code=e.status_code,content={"detail":e.detail})
        except ValueError:return JSONResponse(status_code=400,content={"detail":"Invalid upload size."})
    return await call_next(request)

from fastapi import Request

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith(('/api/voice/','/api/ai/','/api/vision/')):
        return JSONResponse(status_code=422, content={'detail':'Invalid setup request. Check the selected values.'})
    return await request_validation_exception_handler(request, exc)

app.add_api_websocket_route("/api/voice/gemini-live",gemini_live.bridge)
