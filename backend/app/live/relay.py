"""/ws/voice — WebSocket relay between the PWA and either the mock engine or Gemini Live API.

The API key never reaches the browser. All tool calls run server-side.
CORS does not apply to WebSockets, so origin is validated manually (spec §4.2).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.live.mock_engine import MockEngine
from app.live.tools import FUNCTION_DECLARATIONS, ToolDispatcher
from app.services.auth import read_token
from app.services.confirmation import Conversation

logger = logging.getLogger("voicedc.relay")

router = APIRouter(tags=["voice"])

_CLOSE_UNAUTH = 4001
_CLOSE_FORBIDDEN = 4003


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------


@router.websocket("/ws/voice")
async def voice_relay(ws: WebSocket, token: str = Query(...)) -> None:
    settings = ws.app.state.settings

    identity = read_token(token, settings)
    if identity is None or identity.role != "clerk":
        await ws.close(code=_CLOSE_UNAUTH)
        return

    # Manual origin check (CORS middleware does not cover WebSockets).
    origin = ws.headers.get("origin", "")
    if settings.origins and origin not in settings.origins and origin:
        logger.warning("WebSocket origin rejected: %s", origin)
        await ws.close(code=_CLOSE_FORBIDDEN)
        return

    await ws.accept()
    try:
        await _run_session(ws, identity, settings)
    except WebSocketDisconnect:
        logger.debug("Client disconnected")
    except Exception:
        logger.exception("Relay error for user %s", identity.user_id)
        try:
            await ws.send_json({"type": "error", "code": "internal", "message": "Internal error."})
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Session orchestrator
# ---------------------------------------------------------------------------


async def _run_session(ws: WebSocket, identity: Any, settings: Any) -> None:
    # Wait for the start frame.
    raw = await ws.receive_text()
    try:
        start = json.loads(raw)
    except json.JSONDecodeError:
        await ws.send_json({"type": "error", "code": "bad_frame", "message": "Expected JSON."})
        return
    if start.get("type") != "start":
        await ws.send_json({"type": "error", "code": "expected_start", "message": "Send {type:start} first."})
        return

    try:
        session_id = uuid.UUID(start["session_id"])
    except (KeyError, ValueError):
        await ws.send_json({"type": "error", "code": "bad_session_id"})
        return

    language_hint = start.get("language_hint", "auto")
    language = language_hint if language_hint in ("en", "hi", "kn", "te") else "en"

    state = ws.app.state
    conversation = Conversation()

    dispatcher = ToolDispatcher(
        session_id=session_id,
        user_id=identity.user_id,
        factory=state.session_factory,
        dispatch_svc=state.dispatch,
        action_log=state.action_log,
        conversation=conversation,
        language=language,
    )

    if settings.gemini_mode == "live":
        await _run_live(ws, session_id, identity.user_id, dispatcher, settings, conversation)
    else:
        await _run_mock(ws, dispatcher, language)


# ---------------------------------------------------------------------------
# Mock session loop
# ---------------------------------------------------------------------------


async def _run_mock(ws: WebSocket, dispatcher: ToolDispatcher, language: str) -> None:
    engine = MockEngine(dispatcher, language=language)
    await ws.send_json({"type": "status", "state": "listening", "mock": True})

    while True:
        raw = await ws.receive_text()
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            continue

        msg_type = msg.get("type", "")

        if msg_type == "text":
            text = msg.get("text", "").strip()
            if not text:
                continue
            frames = await engine.handle_text(text)
        elif msg_type == "tap_confirm":
            frames = await engine.handle_tap_confirm(str(msg.get("draft_id", "")))
        elif msg_type == "cancel":
            frames = await engine.handle_cancel()
        elif msg_type == "barge_in":
            frames = engine.handle_barge_in()
        elif msg_type == "audio":
            # In mock mode audio is ignored; text is the input channel.
            continue
        elif msg_type == "end":
            break
        else:
            continue

        for frame in frames:
            await ws.send_json(frame)


# ---------------------------------------------------------------------------
# Live session loop (Gemini Live API)
# ---------------------------------------------------------------------------


async def _run_live(
    ws: WebSocket,
    session_id: uuid.UUID,
    user_id: int,
    dispatcher: ToolDispatcher,
    settings: Any,
    conversation: Conversation,
) -> None:
    """Connect to Gemini Live API and proxy audio both ways (spec §4.2, Phase 5)."""
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        await ws.send_json({
            "type": "error",
            "code": "sdk_missing",
            "message": "google-genai not installed. Set GEMINI_MODE=mock for local demo.",
        })
        return

    if not settings.gemini_api_key:
        await ws.send_json({"type": "error", "code": "no_api_key", "message": "GEMINI_API_KEY not set."})
        return

    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options={"api_version": "v1beta"},
    )

    from app.live.prompts import SYSTEM_INSTRUCTION

    model = settings.gemini_live_model or "gemini-4-live"
    config: dict[str, Any] = {
        "response_modalities": ["AUDIO"],
        "system_instruction": SYSTEM_INSTRUCTION,
        "tools": [{"function_declarations": FUNCTION_DECLARATIONS}],
        "input_audio_transcription": {},
        "output_audio_transcription": {},
        "realtime_input_config": {"activity_handling": "START_OF_ACTIVITY_INTERRUPTS"},
    }

    await ws.send_json({"type": "status", "state": "connecting", "mock": False})

    async with client.aio.live.connect(model=model, config=config) as gemini:
        await ws.send_json({"type": "status", "state": "listening", "mock": False})

        # Two concurrent tasks: client→Gemini (send) and Gemini→client (recv).
        send_task = asyncio.create_task(_live_send_loop(ws, gemini))
        recv_task = asyncio.create_task(_live_recv_loop(ws, gemini, dispatcher))
        try:
            await asyncio.gather(send_task, recv_task)
        finally:
            send_task.cancel()
            recv_task.cancel()


async def _live_send_loop(ws: WebSocket, gemini: Any) -> None:
    """Forward client audio and control frames to Gemini."""
    try:
        from google.genai import types
    except ImportError:
        return

    seq = 0
    async for raw in ws.iter_text():
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            continue

        mtype = msg.get("type")
        if mtype == "audio":
            pcm_b64 = msg.get("pcm", "")
            try:
                pcm = base64.b64decode(pcm_b64)
            except Exception:
                continue
            await gemini.send_realtime_input(
                audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000")
            )
        elif mtype == "barge_in":
            # Send a client text message to interrupt (also works with activityHandling).
            await gemini.send_client_content(turns=[], turn_complete=False)
        elif mtype == "tap_confirm":
            # Clerk tapped Confirm in the UI while agent is still listening.
            # Route through dispatcher directly; the result frames go to recv loop.
            draft_id_str = str(msg.get("draft_id", ""))
            try:
                import uuid as _uuid
                draft_id = _uuid.UUID(draft_id_str)
                result = await dispatcher._commit_tap(draft_id)
                for frame in result:
                    await ws.send_json(frame)
            except Exception:
                pass
        elif mtype == "cancel":
            result = await dispatcher._cancel(str(msg.get("draft_id", "")))
            for frame in result:
                await ws.send_json(frame)
        elif mtype == "end":
            break
        seq += 1


async def _live_recv_loop(ws: WebSocket, gemini: Any, dispatcher: ToolDispatcher) -> None:
    """Receive from Gemini: audio, transcripts, tool calls."""
    _confirm_retries: dict[str, int] = {}  # draft_id → consecutive awaiting_confirmation count
    async for response in gemini.receive():
        # Barge-in signal.
        if getattr(response, "server_content", None) and response.server_content.interrupted:
            await ws.send_json({"type": "status", "state": "listening", "mock": False})

        sc = getattr(response, "server_content", None)
        if sc:
            # Agent audio.
            turn = getattr(sc, "model_turn", None)
            if turn:
                for part in getattr(turn, "parts", []):
                    blob = getattr(part, "inline_data", None)
                    if blob:
                        await ws.send_json({
                            "type": "audio",
                            "pcm": base64.b64encode(blob.data).decode(),
                        })
            # Input (clerk) transcript.
            inp_tr = getattr(sc, "input_transcription", None)
            if inp_tr and inp_tr.text:
                await ws.send_json({
                    "type": "transcript",
                    "role": "user",
                    "text": inp_tr.text,
                    "final": True,
                })
                from app.services.common import utcnow
                from app.services.confirmation import Utterance

                now = utcnow()
                dispatcher._conversation.hear(
                    Utterance(text=inp_tr.text, started_at=now, ended_at=now, final=True)
                )
            # Output (agent) transcript.
            out_tr = getattr(sc, "output_transcription", None)
            if out_tr and out_tr.text:
                await ws.send_json({
                    "type": "transcript",
                    "role": "agent",
                    "text": out_tr.text,
                    "final": True,
                })

        # Tool calls.
        tc = getattr(response, "tool_call", None)
        if tc:
            try:
                from google.genai import types
            except ImportError:
                continue
            responses = []
            for fc in tc.function_calls:
                result = await dispatcher.run(fc.name, dict(fc.args))

                # Push derived frames to the client.
                await ws.send_json({
                    "type": "action",
                    "action": fc.name,
                    "detail": {"outcome": result.get("status", "ok")},
                    "mock": False,
                })
                status = result.get("status")
                if status == "ok" and "draft_id" in result:
                    await ws.send_json({"type": "draft", "draft": result})
                elif status in ("saved", "duplicate"):
                    _confirm_retries.pop(result.get("draft_id", ""), None)
                    await ws.send_json({"type": "committed", **result})
                elif status == "blocked":
                    await ws.send_json({"type": "blocked", **result})
                elif status == "ambiguous":
                    await ws.send_json({"type": "choices", "orders": result.get("choices", [])})
                elif status == "awaiting_confirmation" and fc.name == "commit_dispatch":
                    draft_id_key = str(fc.args.get("draft_id", ""))
                    retries = _confirm_retries.get(draft_id_key, 0) + 1
                    _confirm_retries[draft_id_key] = retries
                    if retries >= 3:
                        # Transcript not yet available; surface to clerk rather than loop.
                        _confirm_retries.pop(draft_id_key, None)
                        result = {
                            "status": "blocked",
                            "reason": "confirmation_timeout",
                            "read_back": "I could not hear your confirmation. Please tap Confirm or say yes.",
                        }
                        await ws.send_json({"type": "blocked", **result})

                responses.append(
                    types.FunctionResponse(name=fc.name, id=fc.id, response=result)
                )
            await gemini.send_tool_response(function_responses=responses)
