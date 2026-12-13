"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import accounts, auth, dispatch, health, orders, sessions
from app.live import relay as voice_relay
from app.config import Settings, get_settings
from app.db import make_engine, make_session_factory
from app.errors import CatchUnhandledMiddleware, register_error_handlers
from app.services.action_log import ActionLog
from app.services.dispatch_service import DispatchService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    engine = make_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(title="VoiceDC", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    factory = make_session_factory(engine)
    app.state.session_factory = factory
    app.state.action_log = ActionLog(factory, is_mock=settings.gemini_mode == "mock")
    app.state.dispatch = DispatchService(factory, settings, app.state.action_log)

    # Order matters: the middleware added last is outermost, so CORS wraps error handling.
    app.add_middleware(CatchUnhandledMiddleware)
    # CORS does not apply to WebSockets; /ws/voice (Phase 5) must check Origin itself.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_error_handlers(app)
    for module in (health, auth, sessions, orders, dispatch, accounts, voice_relay):
        app.include_router(module.router)
    return app


app = create_app()
