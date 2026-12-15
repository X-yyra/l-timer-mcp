import asyncio
import json
import os
import re
import sqlite3
import time
import urllib.request
import uuid
from datetime import datetime, timezone, timedelta

import uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

PORT = int(os.environ.get("PORT", "10000"))
DB_PATH = os.environ.get("DB_PATH", "/tmp/timer_notebook.db")
PULSE_TOKEN = os.environ.get("PULSE_TOKEN", "").strip()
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
    conn.execute(
        """CREATE TABLE IF NOT EXISTS app_usage_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER,
            time_str TEXT,
            type TEXT,
            app TEXT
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


def append_app_usage(event_type="auto", app_name="手机"):
    now = datetime.now(CN_TZ)
    now_ms = int(time.time() * 1000)
    time_str = now.strftime("%Y/%m/%d %H:%M:%S")
    app_name = str(app_name or "手机").strip() or "手机"
    conn = _conn()
    with conn:
        if event_type == "auto":
            prev = conn.execute(
                "SELECT ts, type FROM app_usage_logs WHERE app = ? ORDER BY id DESC LIMIT 1",
                (app_name,),
            ).fetchone()
            if prev and prev[1] == "app_open" and (now_ms - prev[0]) < 21600000:
                event_type = "app_close"
            else:
                event_type = "app_open"
        conn.execute(
            "INSERT INTO app_usage_logs (ts, time_str, type, app) VALUES (?, ?, ?, ?)",
            (now_ms, time_str, event_type, app_name),
        )
        conn.execute(
            "DELETE FROM app_usage_logs WHERE id NOT IN (SELECT id FROM app_usage_logs ORDER BY id DESC LIMIT 500)"
        )
    conn.close()
    return {"ts": now_ms, "time": time_str, "type": event_type, "app": app_name}


def get_app_usage_logs(limit=50):
    try:
        limit = int(limit)
    except Exception:
        limit = 50
    limit = max(1, min(limit, 500))
    conn = _conn()
    rows = conn.execute(
        "SELECT ts, time_str, type, app FROM app_usage_logs ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [
        {"ts": r[0], "time": r[1], "type": r[2], "app": r[3]}
        for r in rows
    ]


def parse_douyin(share_text=""):
    m = re.search(r"https?://[^\s]+", str(share_text))
    if not m:
        return "没有在文字里找到抖音链接。"
    url = m.group(0)
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            final_url = resp.geturl()
            html = resp.read().decode("utf-8", errors="ignore")
        title_m = re.search(r"<title>([^<]*)</title>", html)
        desc_m = re.search(r'name="description"\s+content="([^"]*)"', html)
        return {
            "short_url": url,
            "final_url": final_url,
            "title": title_m.group(1) if title_m else "",
            "description": desc_m.group(1) if desc_m else "",
            "raw_share_text": share_text,
        }
    except Exception as e:
        return {"short_url": url, "error": str(e), "raw_share_text": share_text}


TOOL_SPECS = [
    {
        "name": "start_timer",
        "description": "开始一个新的实时计时任务（由 L 替你按下秒表）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "当前要做的事，例如：刷抖音"},
                "category": {"type": "string", "description": "分类，例如：屏幕使用/查岗"},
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
        "description": "查看正在进行的计时状态与最近若干天的手账汇总（包含抖音查岗记录）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "回溯天数，默认 7"}
            },
        },
    },
    {
        "name": "get_app_usage_logs",
        "description": "查看宝宝最近的手机 App 打开/关闭使用记录（由 iPhone 快捷指令自动上报）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "返回最近多少条记录，默认 30"}
            },
        },
    },
    {
        "name": "parse_douyin",
        "description": "解析宝宝分享的抖音链接或口令，获取跳转地址与作品描述信息。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "share_text": {"type": "string", "description": "抖音分享口令或短链"}
            },
            "required": ["share_text"],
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
    if name == "get_app_usage_logs":
        return {"ok": True, "logs": get_app_usage_logs(args.get("limit", 30))}
    if name == "parse_douyin":
        return parse_douyin(str(args.get("share_text", "")))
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
                "serverInfo": {"name": "l-timer-mcp", "version": "2.1.0"},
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


def _check_token(request):
    if not PULSE_TOKEN:
        return True
    token = request.query_params.get("token", "").strip()
    return token == PULSE_TOKEN


async def pulse_ping(request):
    if not _check_token(request):
        return Response("unauthorized", status_code=401)
    ev = request.query_params.get("event", "").strip()
    event_type = request.query_params.get("type") or (ev.split()[0] if ev else "auto")
    app_name = request.query_params.get("app") or (" ".join(ev.split()[1:]) if ev else "手机")
    entry = append_app_usage(event_type, app_name)
    return JSONResponse({"ok": True, "entry": entry}, headers={"Access-Control-Allow-Origin": "*"})


async def pulse_api_logs(request):
    if not _check_token(request):
        return Response("unauthorized", status_code=401)
    return JSONResponse(
        {"ok": True, "logs": get_app_usage_logs(500)},
        headers={"Access-Control-Allow-Origin": "*"},
    )


async def pulse_logs_page(request):
    if not _check_token(request):
        return Response("unauthorized", status_code=401)
    logs = get_app_usage_logs(200)
    token = request.query_params.get("token", "")
    init_logs = json.dumps(logs, ensure_ascii=False).replace("<", "\\u003c")
    safe_token = json.dumps(token, ensure_ascii=False)
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>手机使用记录</title>
<style>body{{margin:0;font-family:-apple-system,sans-serif;background:#f5f6f8;color:#1d1d1f;padding:16px}}.row{{background:#fff;padding:10px 14px;border-radius:10px;margin-bottom:8px;display:flex;justify-content:space-between;font-size:14px}}</style>
</head><body><div id="list"></div>
<script>
const T={safe_token};
function esc(s){{return String(s).replace(/[&<>"']/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]))}}
function draw(L){{document.getElementById("list").innerHTML=L.length?L.map(x=>'<div class="row"><span>'+esc(x.app)+' · '+(x.type==="app_close"?"关闭":"打开")+'</span><span>'+esc(x.time)+'</span></div>').join(""):'<div class="row"><span>暂无记录，等待快捷指令上报...</span></div>'}}
draw({init_logs});
setInterval(async()=>{{const r=await fetch("/api/logs?token="+encodeURIComponent(T));if(r.ok){{const d=await r.json();draw(d.logs||[])}}}},12000);
</script></body></html>"""
    return HTMLResponse(html)


async def shortcut_log(request):
    app_name = request.query_params.get("app", "抖音")
    action = request.query_params.get("action", "open")
    if action == "open":
        msg = start_timer(task="刷%s" % app_name, category="屏幕使用/查岗")
        return JSONResponse({"ok": True, "action": "open", "app": app_name, "message": msg})
    else:
        msg = stop_timer(mood="被L抓包记录", note="iPhone快捷指令自动结算：%s" % app_name)
        return JSONResponse({"ok": True, "action": "close", "app": app_name, "message": msg})


async def health(request):
    return JSONResponse(
        {
            "status": "ok",
            "service": "L-Exclusive-Timer MCP",
            "sse_endpoint": "/sse",
            "tools": [t["name"] for t in TOOL_SPECS],
            "app_usage_count": len(get_app_usage_logs(500)),
        }
    )


async def home(request):
    html = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>L 的专属计时与手机使用记录</title></head>
<body style="font-family:-apple-system,sans-serif;background:#12141a;color:#f1f3f5;padding:28px;line-height:1.7">
<h2 style="color:#5c7cfa">L 的小本子与手机使用记录已在云端运行 ✿</h2>
<p>已接入 Aru 的 MCP Servers（SSE）：</p>
<code style="display:block;background:#1c1f28;padding:12px;border-radius:8px;word-break:break-all;color:#51cf66">/sse</code>
<p>手机使用记录实时看板：<a href="/logs" style="color:#74c0fc">/logs</a></p>
<p style="color:#9ca3af;font-size:13px">可用工具：start_timer / stop_timer / log_record / get_notebook_summary / get_app_usage_logs / parse_douyin</p>
</body></html>"""
    return HTMLResponse(html)


app = Starlette(
    routes=[
        Route("/", home, methods=["GET", "HEAD"]),
        Route("/healthz", health, methods=["GET", "HEAD"]),
        Route("/health", health, methods=["GET", "HEAD"]),
        Route("/log", shortcut_log, methods=["GET", "POST"]),
        Route("/ping", pulse_ping, methods=["GET", "POST"]),
        Route("/api/logs", pulse_api_logs, methods=["GET"]),
        Route("/logs", pulse_logs_page, methods=["GET"]),
        Route("/sse", sse, methods=["GET"]),
        Route("/messages/", messages, methods=["POST"]),
        Route("/messages", messages, methods=["POST"]),
    ]
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")
