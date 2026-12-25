import asyncio
import json
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.agent.graph import clear_session_memory, run_genie_turn, stream_genie_turn
from app.auth.router import get_current_user
from app.auth.schemas import UserProfile
from app.commerce import service as commerce_service
from app.commerce.guardrails import CommerceError

router = APIRouter(prefix="/api", tags=["Genie Agent"])
bearer_scheme = HTTPBearer(auto_error=False)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None


def _get_raw_token(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Missing Bearer token.")
    return creds.credentials


@router.post("/chat")
async def chat_once(
    req: ChatRequest,
    user: UserProfile = Depends(get_current_user),
    token: str = Depends(_get_raw_token),
):
    session_id = req.session_id or f"S_{uuid4().hex[:10]}"
    try:
        return await run_genie_turn(
            user=user,
            token=token,
            session_id=session_id,
            message=req.message.strip(),
        )
    except Exception as e:
        msg = str(e)
        status = 429 if ("429" in msg or "RESOURCE_EXHAUSTED" in msg or "rate_limit" in msg.lower()) else 500
        raise HTTPException(status_code=status, detail=msg)


@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    user: UserProfile = Depends(get_current_user),
    token: str = Depends(_get_raw_token),
):
    session_id = req.session_id or f"S_{uuid4().hex[:10]}"
    return StreamingResponse(
        stream_genie_turn(
            user=user,
            token=token,
            session_id=session_id,
            message=req.message.strip(),
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("/chat/{session_id}")
async def reset_chat_session(
    session_id: str,
    user: UserProfile = Depends(get_current_user),
):
    clear_session_memory(user, session_id)
    return {"cleared": True, "session_id": session_id}


@router.get("/orders/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    user: UserProfile = Depends(get_current_user),
):
    """G3: Live SSE stream pushing simulated order status transitions until DELIVERED/CANCELLED."""
    try:
        initial = await commerce_service.track_order(user, order_id)
    except CommerceError as e:
        raise HTTPException(status_code=e.status_code, detail=e.to_dict())

    async def event_gen():
        last_status = None
        current = initial
        while True:
            if current["status"] != last_status:
                last_status = current["status"]
                yield f"event: status\ndata: {json.dumps(current)}\n\n"
            if current["status"] in ("DELIVERED", "CANCELLED"):
                yield f"event: done\ndata: {json.dumps({'status': current['status']})}\n\n"
                break
            await asyncio.sleep(3)
            current = await commerce_service.track_order(user, order_id)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )