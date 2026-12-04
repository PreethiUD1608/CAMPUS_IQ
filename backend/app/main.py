"""FastAPI application entrypoint registering Member B routers."""

from __future__ import annotations

from fastapi import FastAPI

from app.routes import chat, documents, policies

app = FastAPI(title="Campus IQ API", version="0.1.0")

app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(policies.router)
