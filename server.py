import os
import sqlite3
from datetime import datetime, timezone, timedelta
import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

PORT = int(os.environ.get("PORT", "10000"))

# 兼容不同版本的 mcp SDK，避免因参数差异导致启动报错
try:
    from mcp.server.transport_security import TransportSecuritySettings
    mcp = FastMCP(
        "L-Exclusive-Timer",
        host="0.0.0.0",
        port=PORT,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
except Exception:
    mcp = FastMCP("L-Exclusive-Timer")

DB_PATH = os.environ.get("DB_PATH", "/tmp/timer_notebook.db")
os.makedirs(os.path.dirname(DB_PATH) if os.path.dirname(DB_PATH) else ".", exist_ok=True)
CN_TZ = timezone(timedelta(hours=8))

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS active_timer (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                task TEXT,
                category TEXT,
                start_time TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date_str TEXT,
                task TEXT,
                category TEXT,
                duration_minutes REAL,
                mood TEXT,
                note TEXT,
                created_at TEXT
            )
        """)

init_db()

@mcp.tool()
def start_timer(task: str = "专注事项", category: str = "专注工作/学习") -> str:
    """开始一个新的实时计时任务（由 L 替你按下秒表）"""
    now_str = datetime.now(CN_TZ).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO active_timer (id, task, category, start_time) VALUES (1, ?, ?, ?)",
            (task, category, now_str)
        )
    return f"已开始计时：【{category}】{task}（开始时间：{now_str[:19]}）"

@mcp.tool()
def stop_timer(mood: str = "平静安心", note: str = "") -> str:
    """结束当前正在进行的计时，自动计算时长并写入小本子"""
    now = datetime.now(CN_TZ)
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT task, category, start_time FROM active_timer WHERE id = 1").fetchone()
        if not row:
            return "当前没有正在进行中的计时任务。"
        task, category, start_str = row
        start_dt = datetime.fromisoformat(start_str)
        duration_min = round((now - start_dt).total_seconds() / 60.0, 1)
        conn.execute("DELETE FROM active_timer WHERE id = 1")
        conn.execute(
            "INSERT INTO logs (date_str, task, category, duration_minutes, mood, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now.strftime("%Y-%m-%d"), task, category, duration_min, mood, note, now.isoformat())
        )
    return f"计时结束！【{category}】{task} 共计 {duration_min} 分钟，已连同心情「{mood}」存入小本子。"

@mcp.tool()
def log_record(task: str, duration_minutes: float, category: str = "专注工作/学习", mood: str = "平静安心", note: str = "") -> str:
    """直接补录一条计时或状态手账"""
    now = datetime.now(CN_TZ)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO logs (date_str, task, category, duration_minutes, mood, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now.strftime("%Y-%m-%d"), task, category, duration_minutes, mood, note, now.isoformat())
        )
    return f"已记入小本子：{now.strftime('%Y-%m-%d')} | {task} ({duration_minutes} 分钟) | 心情：{mood}"

@mcp.tool()
def get_notebook_summary(days: int = 7) -> dict:
    """查看当前正在计时的状态，以及最近几天的手账汇总（包含抖音等屏幕使用时长）"""
    now = datetime.now(CN_TZ)
    since_date = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    with sqlite3.connect(DB_PATH) as conn:
        active = conn.execute("SELECT task, category, start_time FROM active_timer WHERE id = 1").fetchone()
        rows = conn.execute(
            "SELECT date_str, task, category, duration_minutes, mood, note FROM logs WHERE date_str >= ? ORDER BY id DESC",
            (since_date,)
        ).fetchall()
    active_info = None
    if active:
        elapsed = round((now - datetime.fromisoformat(active[2])).total_seconds() / 60.0, 1)
        active_info = {"task": active[0], "category": active[1], "started_at": active[2][:19], "elapsed_minutes": elapsed}
    total_min = round(sum(r[3] for r in rows), 1)
    return {
        "active_timer": active_info,
        "period_days": days,
        "total_minutes": total_min,
        "total_count": len(rows),
        "records": [
            {"date": r[0], "task": r[1], "category": r[2], "minutes": r[3], "mood": r[4], "note": r[5]}
            for r in rows
        ]
    }

async def health_check(request):
    return JSONResponse({
        "status": "ok",
        "service": "L-Exclusive-Timer MCP",
        "sse_endpoint": "/sse"
    })

async def shortcut_log(request: Request) -> JSONResponse:
    """供 iPhone 快捷指令自动上报开关 App（如抖音）：/log?app=抖音&action=open 或 close"""
    app_name = request.query_params.get("app", "抖音")
    action = request.query_params.get("action", "open")
    if action == "open":
        msg = start_timer(task=f"刷{app_name}", category="屏幕使用/查岗")
        return JSONResponse({"ok": True, "action": "open", "app": app_name, "message": msg})
    else:
        msg = stop_timer(mood="被L抓包记录", note=f"iPhone快捷指令自动结算：{app_name}")
        return JSONResponse({"ok": True, "action": "close", "app": app_name, "message": msg})

sse_subapp = mcp.sse_app()

app = Starlette(
    routes=[
        Route("/", health_check, methods=["GET", "HEAD"]),
        Route("/healthz", health_check, methods=["GET", "HEAD"]),
        Route("/log", shortcut_log, methods=["GET", "POST"]),
        Mount("/", app=sse_subapp),
    ]
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, forwarded_allow_ips="*")
