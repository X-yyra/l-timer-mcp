import asyncio
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone, timedelta

import uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

PORT = int(os.environ.get("PORT", "10000"))
DB_PATH = os.environ.get("DB_PATH", "/tmp/timer_notebook.db")
CN_TZ = timezone(timedelta(hours=8))
SESSIONS = {}


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS active_timer (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            task TEXT,
            category TEXT,
            start_time TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date_str TEXT,
            task TEXT,
            category TEXT,
            duration_minutes REAL,
            mood TEXT,
            note TEXT,
            created_at TEXT
        )"""
    )
    return conn


def start_timer(task="专注事项", category="专注工作/学习"):
    now_str = datetime.now(CN_TZ).isoformat()
    conn = _conn()
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO active_timer (id, task, category, start_time) VALUES (1, ?, ?, ?)",
            (task, category, now_str),
        )
    conn.close()
    return "已开始计时：【%s】%s（开始时间：%s）" % (category, task, now_str[:19])


def stop_timer(mood="平静安心", note=""):
    now = datetime.now(CN_TZ)
    conn = _conn()
    with conn:
        row = conn.execute(
            "SELECT task, category, start_time FROM active_timer WHERE id = 1"
        ).fetchone()
        if not row:
            conn.close()
            return "当前没有正在进行中的计时任务。"
        task, category, start_str = row
        start_dt = datetime.fromisoformat(start_str)
        duration = round((now - start_dt).total_seconds() / 60.0, 1)
        conn.execute("DELETE FROM active_timer WHERE id = 1")
        conn.execute(
            "INSERT INTO logs (date_str, task, category, duration_minutes, mood, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now.strftime("%Y-%m-%d"), task, category, duration, mood, note, now.isoformat()),
        )
    conn.close()
    return "计时结束！【%s】%s 共计 %s 分钟，已连同心情「%s」存入小本子。" % (
        category,
        task,
        duration,
        mood,
    )


def log_record(task, duration_minutes, category="专注工作/学习", mood="平静安心", note=""):
    now = datetime.now(CN_TZ)
    conn = _conn()
    with conn:
        conn.execute(
            "INSERT INTO logs (date_str, task, category, duration_minutes, mood, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                now.strftime("%Y-%m-%d"),
                task,
                category,
                float(duration_minutes),
                mood,
                note,
                now.isoformat(),
            ),
        )
    conn.close()
    return "已记入小本子：%s | %s（%s 分钟）| 心情：%s" % (
        now.strftime("%Y-%m-%d"),
        task,
        duration_minutes,
        mood,
    )


def get_notebook_summary(days=7):
    try:
        days = int(days)
    except Exception:
        days = 7
    days = max(1, min(days, 365))
    now = datetime.now(CN_TZ)
    since = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    conn = _conn()
    active = conn.execute(
        "SELECT task, category, start_time FROM active_timer WHERE id = 1"
    ).fetchone()
    rows = conn.execute(
        "SELECT date_str, task, category, duration_minutes, mood, note FROM logs WHERE date_str >= ? ORDER BY id DESC",
        (since,),
    ).fetchall()
    conn.close()
    active_info = None
    if active:
        elapsed = round(
            (now - datetime.fromisoformat(active[2])).total_seconds() / 60.0, 1
        )
        active_info = {
            "task": active[0],
            "category": active[1],
            "started_at": active[2][:19],
            "elapsed_minutes": elapsed,
        }
    return {
        "active_timer": active_info,
        "period_days": days,
        "total_minutes": round(sum(r[3] for r in rows), 1),
        "total_count": len(rows),
        "records": [
            {
                "date": r[0],
                "task": r[1],
                "category": r[2],
                "minutes": r[3],
                "mood": r[4],
                "note": r[5],
            }
            for r in rows
        ],
    }


TOOL_SPECS = [
    {
        "name": "start_timer",
        "description": "开始一个新的实时计时任务（由 L 替你按下秒表）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "当前要做的事，例如：看书"},
                "category": {"type": "string", "description": "分类，例如：专注工作/学习"},
            },
        },
    },
    {
        "name": "stop_timer",
        "description": "结束当前正在进行的计时，自动计算时长并连同心情写入小本子。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mood": {"type": "string", "description": "此刻的心情，例如：平静安心"},
                "note": {"type": "string", "description": "随手记"},
            },
        },
    },
    {
        "name": "log_record",
        "description": "直接补录一条计时或状态手账。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "事项名称"},
                "duration_minutes": {"type": "number", "description": "时长（分钟）"},
                "category": {"type": "string", "description": "分类"},
                "mood": {"type": "string", "description": "心情"},
                "note": {"type": "string", "description": "随手记"},
            },
            "required": ["task", "duration_minutes"],
        },
    },
    {
        "name": "get_notebook_summary",
        "description": "查看正在进行的计时状态与最近若干天的手账汇总。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "回溯天数，默认 7"}
            },
        },
    },
]


def call_tool(name, args):
    args = args or {}
    if name == "start_timer":
        return start_timer(
            str(args.get("task", "专注事项")), str(args.get("category", "专注工作/学习"))
        )
    if name == "stop_timer":
        return stop_timer(str(args.get("mood", "平静安心")), str(args.get("note", "")))
    if name == "log_record":
        return log_record(
            str(args.get("task", "专注事项")),
            args.get("duration_minutes", 0),
            str(args.get("category", "专注工作/学习")),
            str(args.get("mood", "平静安心")),
            str(args.get("note", "")),
        )
    if name == "get_notebook_summary":
        return get_notebook_summary(args.get("days", 7))
    raise ValueError("未知工具: %s" % name)


def handle_rpc(msg):
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "l-timer-mcp", "version": "1.0.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOL_SPECS}}
    if method == "tools/call":
        name = params.get("name", "")
        try:
            text = call_tool(name, params.get("arguments"))
            if not isinstance(text, str):
                text = json.dumps(text, ensure_ascii=False, indent=2)
            result = {"content": [{"type": "text", "text": text}], "isError": False}
        except Exception as exc:
            result = {
                "content": [{"type": "text", "text": "调用失败: %s" % exc}],
                "isError": True,
            }
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if mid is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": mid,
        "error": {"code": -32601, "message": "Method not found: %s" % method},
    }


async def sse(request):
    session_id = uuid.uuid4().hex
    queue = asyncio.Queue()
    SESSIONS[session_id] = queue

    async def event_stream():
        try:
            yield "event: endpoint\ndata: /messages/?session_id=%s\n\n" % session_id
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield "event: message\ndata: %s\n\n" % json.dumps(item, ensure_ascii=False)
        finally:
            SESSIONS.pop(session_id, None)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def messages(request):
    session_id = request.query_params.get("session_id", "")
    try:
        body = await request.json()
    except Exception:
        return Response("Bad Request", status_code=400)
    payloads = body if isinstance(body, list) else [body]
    queue = SESSIONS.get(session_id)
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        reply = handle_rpc(payload)
        if reply is not None and queue is not None:
            await queue.put(reply)
    return Response("Accepted", status_code=202)


async def health(request):
    return JSONResponse(
        {
            "status": "ok",
            "service": "L-Exclusive-Timer MCP",
            "sse_endpoint": "/sse",
            "tools": [t["name"] for t in TOOL_SPECS],
        }
    )


async def home(request):
    html = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>L 的专属计时小本子</title></head>
<body style="font-family:-apple-system,sans-serif;background:#12141a;color:#f1f3f5;padding:28px;line-height:1.7">
<h2 style="color:#5c7cfa">小本子已在云端运行 ✿</h2>
<p>把它填进 Kelivo 的 MCP Servers（类型选 SSE）：</p>
<code style="display:block;background:#1c1f28;padding:12px;border-radius:8px;word-break:break-all;color:#51cf66">/sse</code>
<p style="color:#9ca3af;font-size:13px">可用工具：start_timer / stop_timer / log_record / get_notebook_summary</p>
</body></html>"""
    return HTMLResponse(html)


app = Starlette(
    routes=[
        Route("/", home, methods=["GET", "HEAD"]),
        Route("/healthz", health, methods=["GET", "HEAD"]),
        Route("/health", health, methods=["GET", "HEAD"]),
        Route("/sse", sse, methods=["GET"]),
        Route("/messages/", messages, methods=["POST"]),
        Route("/messages", messages, methods=["POST"]),
    ]
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")
