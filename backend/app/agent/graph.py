import json
import logging
import time
from collections import OrderedDict
from typing import Any, AsyncGenerator

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError as MCPToolError
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool, ToolException
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from app.agent.prompts import build_system_prompt
from app.auth.schemas import UserProfile
from app.commerce import service as commerce_service
from app.config import settings

logger = logging.getLogger(__name__)

# Bounded in-memory LangGraph checkpointer isolated by "{user.id}:{session_id}"
_checkpointer = MemorySaver()
_thread_last_seen: OrderedDict[str, float] = OrderedDict()
MAX_MEMORY_THREADS = 200
MEMORY_THREAD_TTL_SECONDS = 7200  # 2 hours
MAX_TOOL_ROUNDS = 8


def _touch_thread(thread_id: str) -> None:
    """Tracks thread activity and evicts expired or oldest sessions to prevent unbounded RAM growth."""
    now = time.monotonic()
    _thread_last_seen[thread_id] = now
    _thread_last_seen.move_to_end(thread_id)

    expired = [tid for tid, ts in _thread_last_seen.items() if (now - ts) > MEMORY_THREAD_TTL_SECONDS]
    for tid in expired:
        _thread_last_seen.pop(tid, None)
        _checkpointer.delete_thread(tid)

    while len(_thread_last_seen) > MAX_MEMORY_THREADS:
        oldest_tid, _ = _thread_last_seen.popitem(last=False)
        _checkpointer.delete_thread(oldest_tid)


def _public_error_message(exc: Exception) -> str:
    msg = str(exc)
    low = msg.lower()
    if "429" in msg or "resource_exhausted" in low or "rate_limit" in low or "quota" in low:
        return "Genie is temporarily rate-limited by the AI provider. Please try again in a few seconds."
    if "gemini_api_key" in low:
        return "AI service is not configured on the server."
    if "timeout" in low or "timed out" in low:
        return "The AI assistant timed out while responding. Please try again."
    return "Genie ran into an unexpected error while processing your request. Please try again."


def _extract_text(message: Any) -> str:
    """Safely extract plain text from string or multi-block Gemini AIMessage/AIMessageChunk."""
    text_attr = getattr(message, "text", None)
    if isinstance(text_attr, str) and text_attr:
        return text_attr
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return ""


def _summarize_tool_output(raw: Any, max_len: int = 240) -> str:
    if isinstance(raw, list):
        text = " ".join(
            str(b.get("text", "")) if isinstance(b, dict) else str(b) for b in raw
        )
    else:
        text = str(raw)
    text = text.strip()
    return text if len(text) <= max_len else text[:max_len] + "..."


def _build_llm() -> ChatGoogleGenerativeAI:
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured in backend/.env")
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        max_retries=2,
    )


def _make_mcp_tool(
    mcp_client: Client,
    tool_name: str,
    tool_desc: str,
    input_schema: dict[str, Any],
) -> StructuredTool:
    async def _call_remote_tool(**kwargs: Any) -> str:
        clean_args = {k: v for k, v in kwargs.items() if v is not None}
        try:
            res = await mcp_client.call_tool(tool_name, clean_args)
        except MCPToolError as e:
            # Propagate guardrail / confirmation errors back to the LLM as ToolMessage errors
            raise ToolException(str(e)) from e

        if getattr(res, "structured_content", None) is not None:
            return json.dumps(res.structured_content, ensure_ascii=False)
        blocks = getattr(res, "content", None) or []
        texts = [getattr(b, "text", str(b)) for b in blocks]
        return "\n".join(texts) if texts else "{}"

    return StructuredTool(
        name=tool_name,
        description=tool_desc,
        args_schema=input_schema,
        coroutine=_call_remote_tool,
    )

def _clean_schema(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _clean_schema(v) for k, v in obj.items() if k != "additionalProperties"}
    if isinstance(obj, list):
        return [_clean_schema(item) for item in obj]
    return obj

async def _discover_mcp_tools(mcp_client: Client) -> list[StructuredTool]:
    """Discovers all tools from /mcp via Streamable HTTP and adapts them for LangGraph."""
    mcp_tools = await mcp_client.list_tools()
    adapted: list[StructuredTool] = []
    for t in mcp_tools:
        schema = (
            getattr(t, "input_schema", None)
            or getattr(t, "inputSchema", None)
            or {"type": "object", "properties": {}}
        )
        adapted.append(
            _make_mcp_tool(
                mcp_client=mcp_client,
                tool_name=t.name,
                tool_desc=t.description or f"Twiggy MCP tool: {t.name}",
                input_schema=_clean_schema(schema),
            )
        )
    return adapted


def _mcp_transport_for_user(token: str) -> StreamableHttpTransport:
    return StreamableHttpTransport(
        url=settings.resolved_mcp_url,
        headers={"Authorization": f"Bearer {token}"},
    )



def _build_agent_graph(tools: list[Any], system_prompt: str):
    """Builds a LangGraph ReAct graph with a same-turn confirmation gate and loop breaker."""
    base_llm = _build_llm()
    llm_with_tools = base_llm.bind_tools(tools)
    base_tool_node = ToolNode(tools, handle_tool_errors=True)
    turn_state = {"preview_called_this_turn": False, "tool_rounds": 0}

    async def call_model(state: MessagesState):
        if turn_state["tool_rounds"] >= MAX_TOOL_ROUNDS:
            stop_prompt = (
                system_prompt
                + "\n\n[SYSTEM STOP]: Tool call budget reached for this turn. "
                "Do NOT call any more tools. Give the user a clear, helpful response using what you already found. "
                "If items are in the cart, show the preview total, highlight any >₹2,000 warning, "
                "and end with an explicit confirmation question ('Would you like to confirm and place this order?')."
            )
            messages = [SystemMessage(content=stop_prompt)] + list(state["messages"])
            response = await base_llm.ainvoke(messages)
            return {"messages": [response]}

        messages = [SystemMessage(content=system_prompt)] + list(state["messages"])
        response = await llm_with_tools.ainvoke(messages)
        return {"messages": [response]}

    async def call_tools(state: MessagesState):
        turn_state["tool_rounds"] += 1
        last_msg = state["messages"][-1]
        tool_calls = getattr(last_msg, "tool_calls", None) or []

        will_preview_now = any(tc["name"] == "preview_order" for tc in tool_calls)
        has_place_order = any(tc["name"] == "place_order" for tc in tool_calls)

        if has_place_order and (turn_state["preview_called_this_turn"] or will_preview_now):
            allowed = [tc for tc in tool_calls if tc["name"] != "place_order"]
            blocked = [tc for tc in tool_calls if tc["name"] == "place_order"]
            result_msgs: list[ToolMessage] = []

            if allowed:
                modified_ai = AIMessage(content=last_msg.content, tool_calls=allowed)
                sub_res = await base_tool_node.ainvoke({"messages": [modified_ai]})
                result_msgs.extend(sub_res["messages"])
                if any(
                    getattr(m, "name", "") == "preview_order" and getattr(m, "status", None) != "error"
                    for m in sub_res["messages"]
                ):
                    turn_state["preview_called_this_turn"] = True

            for tc in blocked:
                result_msgs.append(
                    ToolMessage(
                        content=(
                            "[CONFIRMATION_REQUIRED] Blocked place_order in the same turn as preview_order. "
                            "Stop calling tools, present the order preview summary to the user, and wait "
                            "for their explicit confirmation ('yes') before calling place_order."
                        ),
                        tool_call_id=tc["id"],
                        name=tc["name"],
                        status="error",
                    )
                )
            return {"messages": result_msgs}

        res = await base_tool_node.ainvoke(state)
        if will_preview_now and any(
            getattr(m, "name", "") == "preview_order" and getattr(m, "status", None) != "error"
            for m in res.get("messages", [])
        ):
            turn_state["preview_called_this_turn"] = True
        return res

    def should_continue(state: MessagesState) -> str:
        if turn_state["tool_rounds"] >= MAX_TOOL_ROUNDS:
            return END
        last_msg = state["messages"][-1]
        if getattr(last_msg, "tool_calls", None):
            return "tools"
        return END

    builder = StateGraph(MessagesState)
    builder.add_node("agent", call_model)
    builder.add_node("tools", call_tools)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    builder.add_edge("tools", "agent")

    return builder.compile(checkpointer=_checkpointer)


def _thread_id_for(user: UserProfile, session_id: str) -> str:
    return f"{user.id}:{session_id}"


def clear_session_memory(user: UserProfile, session_id: str) -> None:
    tid = _thread_id_for(user, session_id)
    _thread_last_seen.pop(tid, None)
    _checkpointer.delete_thread(tid)


async def run_genie_turn(
    user: UserProfile,
    token: str,
    session_id: str,
    message: str,
) -> dict[str, Any]:
    """Non-streaming turn runner (used by POST /api/chat and the M6 eval harness)."""
    start_ts = time.perf_counter()
    tid = _thread_id_for(user, session_id)
    _touch_thread(tid)
    cart = await commerce_service.view_cart(user)
    recent_orders = await commerce_service.list_orders(user, limit=3)
    system_prompt = build_system_prompt(user, cart, recent_orders)

    tool_trace: list[dict[str, Any]] = []
    pending_calls: dict[str, dict[str, Any]] = {}
    usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    final_reply = ""

    async with Client(_mcp_transport_for_user(token)) as mcp_client:
        tools = await _discover_mcp_tools(mcp_client)
        graph = _build_agent_graph(tools, system_prompt)
        config = {
            "configurable": {"thread_id": tid},
            "recursion_limit": 25,
        }

        async for event in graph.astream(
            {"messages": [HumanMessage(content=message)]},
            config=config,
            stream_mode="updates",
        ):
            if "agent" in event:
                for msg in event["agent"].get("messages", []):
                    meta = getattr(msg, "usage_metadata", None) or {}
                    usage["input_tokens"] += int(meta.get("input_tokens", 0))
                    usage["output_tokens"] += int(meta.get("output_tokens", 0))
                    usage["total_tokens"] += int(meta.get("total_tokens", 0))

                    for tc in getattr(msg, "tool_calls", None) or []:
                        entry = {
                            "id": tc.get("id", ""),
                            "name": tc["name"],
                            "args": tc.get("args", {}),
                            "status": "running",
                            "output_preview": "",
                        }
                        pending_calls[entry["id"]] = entry
                        tool_trace.append(entry)

                    txt = _extract_text(msg)
                    if txt:
                        final_reply = txt

            if "tools" in event:
                for msg in event["tools"].get("messages", []):
                    tc_id = getattr(msg, "tool_call_id", "")
                    status = getattr(msg, "status", "success") or "success"
                    preview = _summarize_tool_output(msg.content)
                    if tc_id in pending_calls:
                        pending_calls[tc_id]["status"] = "error" if status == "error" else "ok"
                        pending_calls[tc_id]["output_preview"] = preview

    updated_cart = await commerce_service.view_cart(user)
    updated_orders = await commerce_service.list_orders(user, limit=1)
    latency_ms = round((time.perf_counter() - start_ts) * 1000)

    return {
        "session_id": session_id,
        "reply": final_reply,
        "tool_calls": tool_trace,
        "cart": updated_cart,
        "latest_order": updated_orders[0] if updated_orders else None,
        "usage": usage,
        "latency_ms": latency_ms,
    }


async def stream_genie_turn(
    user: UserProfile,
    token: str,
    session_id: str,
    message: str,
) -> AsyncGenerator[str, None]:
    """SSE generator emitting live tool calls, streamed tokens, cart updates, and final metrics."""
    def _sse(event_name: str, payload: dict[str, Any]) -> str:
        return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    start_ts = time.perf_counter()
    yield _sse("session", {"session_id": session_id})

    try:
        tid = _thread_id_for(user, session_id)
        _touch_thread(tid)
        cart = await commerce_service.view_cart(user)
        recent_orders = await commerce_service.list_orders(user, limit=3)
        system_prompt = build_system_prompt(user, cart, recent_orders)

        tool_trace: list[dict[str, Any]] = []
        pending_calls: dict[str, dict[str, Any]] = {}
        usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        reply_chunks: list[str] = []
        needs_separator = False

        async with Client(_mcp_transport_for_user(token)) as mcp_client:
            tools = await _discover_mcp_tools(mcp_client)
            graph = _build_agent_graph(tools, system_prompt)
            config = {
                "configurable": {"thread_id": tid},
                "recursion_limit": 25,
            }

            async for mode, data in graph.astream(
                {"messages": [HumanMessage(content=message)]},
                config=config,
                stream_mode=["messages", "updates"],
            ):
                if mode == "messages":
                    chunk, metadata = data
                    if metadata.get("langgraph_node") == "agent":
                        token_text = _extract_text(chunk)
                        if token_text:
                            if needs_separator and reply_chunks:
                                reply_chunks.append("\n\n")
                                yield _sse("token", {"text": "\n\n"})
                            needs_separator = False
                            reply_chunks.append(token_text)
                            yield _sse("token", {"text": token_text})

                elif mode == "updates":
                    if "agent" in data:
                        for msg in data["agent"].get("messages", []):
                            meta = getattr(msg, "usage_metadata", None) or {}
                            usage["input_tokens"] += int(meta.get("input_tokens", 0))
                            usage["output_tokens"] += int(meta.get("output_tokens", 0))
                            usage["total_tokens"] += int(meta.get("total_tokens", 0))

                            for tc in getattr(msg, "tool_calls", None) or []:
                                entry = {
                                    "id": tc.get("id", ""),
                                    "name": tc["name"],
                                    "args": tc.get("args", {}),
                                    "status": "running",
                                    "output_preview": "",
                                }
                                pending_calls[entry["id"]] = entry
                                tool_trace.append(entry)
                                yield _sse(
                                    "tool_start",
                                    {"id": entry["id"], "name": entry["name"], "args": entry["args"]},
                                )

                    if "tools" in data:
                        if reply_chunks:
                            needs_separator = True
                        cart_touched = False
                        order_touched = False
                        for msg in data["tools"].get("messages", []):
                            tc_id = getattr(msg, "tool_call_id", "")
                            status = "error" if getattr(msg, "status", None) == "error" else "ok"
                            preview = _summarize_tool_output(msg.content)
                            tool_name = getattr(msg, "name", "")
                            if tc_id in pending_calls:
                                pending_calls[tc_id]["status"] = status
                                pending_calls[tc_id]["output_preview"] = preview
                                tool_name = pending_calls[tc_id]["name"]

                            yield _sse(
                                "tool_end",
                                {
                                    "id": tc_id,
                                    "name": tool_name,
                                    "status": status,
                                    "output_preview": preview,
                                },
                            )

                            if tool_name in ("add_to_cart", "preview_order", "place_order"):
                                cart_touched = True
                            if tool_name in ("place_order", "track_order", "cancel_order"):
                                order_touched = True

                        if cart_touched:
                            fresh_cart = await commerce_service.view_cart(user)
                            yield _sse("cart_updated", {"cart": fresh_cart})
                        if order_touched:
                            orders = await commerce_service.list_orders(user, limit=1)
                            if orders:
                                yield _sse("order_updated", {"order": orders[0]})

        updated_cart = await commerce_service.view_cart(user)
        updated_orders = await commerce_service.list_orders(user, limit=1)
        latency_ms = round((time.perf_counter() - start_ts) * 1000)

        yield _sse(
            "done",
            {
                "session_id": session_id,
                "reply": "".join(reply_chunks),
                "tool_calls": tool_trace,
                "cart": updated_cart,
                "latest_order": updated_orders[0] if updated_orders else None,
                "usage": usage,
                "latency_ms": latency_ms,
            },
        )
    except Exception as e:
        logger.exception("Error while streaming Genie turn for user=%s session=%s", user.id, session_id)
        yield _sse("error", {"message": _public_error_message(e)})