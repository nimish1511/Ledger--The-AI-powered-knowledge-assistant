"""Aggregates all v1 routers under a single APIRouter mounted in main.py."""
from fastapi import APIRouter

from app.api.v1 import analytics, auth, chat, documents, feedback, health, ingestion, search, sources, users

api_router = APIRouter()
api_router.include_router(health.router)  # no prefix — /health and /metrics at API root
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(sources.router)
api_router.include_router(ingestion.router)
api_router.include_router(documents.router)
api_router.include_router(search.router)
api_router.include_router(chat.router)
api_router.include_router(feedback.router)
api_router.include_router(analytics.router)
