"""HTTP 服务：Starlette + Uvicorn（均为本机已有依赖，无需 pip install）。

路由
----
GET  /                 前端页面
GET  /api/health       健康检查
GET  /api/kb           知识库统计
GET  /api/sites        景点卡
GET  /api/food         美食卡
GET  /api/ich          非遗卡
GET  /api/issues       保护议题
GET  /api/stats        旅游数据
GET  /api/quiz         课堂小测
POST /api/search       检索（调试/答辩演示用）
POST /api/route        路线规划
POST /api/chat         对话（SSE 流式）
"""

from __future__ import annotations

import json
from threading import Event
import os
from io import BytesIO
from collections import deque
from time import monotonic
import qrcode
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import iterate_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .chat import stream
from . import public_ai
from starlette.concurrency import run_in_threadpool
from .kb import KnowledgeBase
from .planner import THEMES, build_route

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"

kb = KnowledgeBase()
_PATH_CACHE: dict[tuple, list] = {}


# ------------------------------------------------------------------ 只读接口
async def health(request):
    return JSONResponse({
        "ok": True,
        "kb": kb.stats_of(),
        "llm": "offline",
        "edition": "public",
    })


async def kb_stats(request):
    return JSONResponse(kb.stats_of())


async def sites(request):
    return JSONResponse([{k: v for k, v in s.items() if k != "coord"} | {"coord": s.get("coord")} for s in kb.sites])


async def food(request):
    return JSONResponse(kb.food)


async def ich(request):
    return JSONResponse(kb.ich)


async def issues(request):
    return JSONResponse(kb.policies)


async def stats(request):
    return JSONResponse(kb.stats)


async def themes(request):
    return JSONResponse({k: {"desc": v["desc"]} for k, v in THEMES.items()})


async def deep_list(request):
    return JSONResponse([{"id": d["id"], "name": d["name"], "hook": d.get("hook", "")} for d in kb.deep])


async def deep_one(request):
    d = kb.deep_by_id.get(request.path_params["sid"])
    if not d:
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse(d)


async def life(request):
    return JSONResponse({
        "streets": kb.streets,
        "customs": kb.customs,
        "memory": kb.memory,
        "transport": kb.transport,
    })


async def storylines(request):
    return JSONResponse(kb.storylines)


async def scholars(request):
    return JSONResponse(kb.scholars)


async def search(request):
    body = await request.json()
    q = (body.get("q") or "").strip()
    hits = kb.search(q, k=int(body.get("k", 5)))
    return JSONResponse([{"passage": p.to_dict(), "score": s} for p, s in hits])


# -------------------------------------------------------------------- 小测
async def quiz(request):
    from .quiz import build_quiz

    return JSONResponse(build_quiz(kb))


# -------------------------------------------------------------------- 路线
async def route(request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    plan = build_route(
        kb,
        theme=body.get("theme", "世遗精华"),
        days=float(body.get("days", 1)),
        pace=body.get("pace", "标准"),
        start_time=body.get("start_time") or None,
    )
    return JSONResponse(plan)


# -------------------------------------------------------------------- 对话
def _stream(body, cancelled=None):
    public = {"messages": body.get("messages"), "lang": body.get("lang"),
              "itinerary": body.get("itinerary"), "mode": "offline"}
    return stream(kb, public, {"api_key": "", "base_url": "", "model": ""}, cancelled)


async def quota(request):
    uid = public_ai.visitor(request)
    info, _ = await run_in_threadpool(public_ai.quota, uid)
    response = JSONResponse(info, headers={"Cache-Control": "private, no-store"})
    response.set_cookie(public_ai.COOKIE, uid, max_age=86400 * 30, secure=True,
                        httponly=True, samesite="lax", path="/")
    return response


def public_events(body, uid, cancelled):
    if body.get("deepseek") is True and body.get("lang", "zh") == "zh":
        for event in public_ai.explain(kb, body, uid, cancelled):
            yield event
            if event.startswith("event: done"):
                return
    yield from _stream(body, cancelled)


async def events(body, uid):
    cancelled = Event()
    try:
        async for event in iterate_in_threadpool(public_events(body, uid, cancelled)):
            yield event
    finally:
        cancelled.set()


# Single free instance, rolling global budget for the classroom demo.
recent = deque()


async def chat(request):
    now = monotonic()
    while recent and now - recent[0] >= 60:
        recent.popleft()
    if len(recent) >= 180:
        return JSONResponse({"error": "busy"}, status_code=429)
    recent.append(now)
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse({"error": "invalid request"}, status_code=400)
    if not isinstance(body, dict) or not isinstance(body.get("messages"), list):
        return JSONResponse({"error": "missing messages"}, status_code=400)
    if body.get("lang") not in (None, "zh", "pt", "en"):
        return JSONResponse({"error": "invalid language"}, status_code=400)
    uid = public_ai.visitor(request)
    if uid != request.cookies.get(public_ai.COOKIE):
        body["deepseek"] = False
    return StreamingResponse(
        events(body, uid),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def share_qr(request):
    url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not url.startswith("https://"):
        return Response(status_code=404)
    data = BytesIO()
    qrcode.make(url + "/", box_size=14, border=4).save(data)
    return Response(data.getvalue(), media_type="image/png")


async def index(request):
    return FileResponse(WEB / "index.html")


def create_app() -> Starlette:
    routes = [
        Route("/", index),
        Route("/api/health", health),
        Route("/api/quota", quota),
        Route("/api/kb", kb_stats),
        Route("/api/sites", sites),
        Route("/api/food", food),
        Route("/api/ich", ich),
        Route("/api/issues", issues),
        Route("/api/stats", stats),
        Route("/api/themes", themes),
        Route("/api/deep", deep_list),
        Route("/api/deep/{sid}", deep_one),
        Route("/api/life", life),
        Route("/api/storylines", storylines),
        Route("/api/scholars", scholars),
        Route("/api/quiz", quiz),
        Route("/api/search", search, methods=["POST"]),
        Route("/api/route", route, methods=["POST"]),
        Route("/api/chat", chat, methods=["POST"]),
        Route("/share.png", share_qr),
        Mount("/static", StaticFiles(directory=str(WEB)), name="static"),
    ]
    return Starlette(routes=routes)
