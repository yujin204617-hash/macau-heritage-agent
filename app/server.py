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

import asyncio
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import iterate_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import llm
from .kb import KnowledgeBase
from .planner import THEMES, build_route
from .rag import coverage

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"

kb = KnowledgeBase()
_PATH_CACHE: dict[tuple, list] = {}


def _env() -> dict:
    """读取 .env（极简实现，避免引入 python-dotenv）。"""
    cfg = {
        "api_key": os.environ.get("DEEPSEEK_API_KEY", ""),
        "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
    }
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if k.strip() == "DEEPSEEK_API_KEY" and v:
                cfg["api_key"] = v
            elif k.strip() == "DEEPSEEK_BASE_URL" and v:
                cfg["base_url"] = v
            elif k.strip() == "DEEPSEEK_MODEL" and v:
                cfg["model"] = v
    return cfg


# ------------------------------------------------------------------ 只读接口
async def health(request):
    cfg = _env()
    return JSONResponse({
        "ok": True,
        "kb": kb.stats_of(),
        "llm": "api" if cfg["api_key"] else "offline",
        "model": cfg["model"],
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
def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _chunks(text: str, size: int = 10):
    for i in range(0, len(text), size):
        yield text[i : i + size]


def _stream(body: dict):
    """同步生成 SSE 事件；由线程池执行，避免阻塞事件循环。"""
    messages = body.get("messages") or []
    query = (messages[-1]["content"] if messages else "").strip()
    if not query:
        yield _sse("error", {"message": "请输入问题"})
        return

    cfg = _env()
    api_key = (body.get("api_key") or cfg["api_key"] or "").strip()
    base_url = body.get("base_url") or cfg["base_url"]
    model = body.get("model") or cfg["model"]
    use_llm = bool(api_key) and body.get("mode", "auto") != "offline"
    lang = (body.get("lang") or "zh").lower()

    # 有 Key 且中文：走「模型主导 + 工具」的智能体；失败再退回本地引擎
    if use_llm and lang == "zh":
        from . import agent as agent_mod

        emitted = False
        try:
            for ev, payload in agent_mod.stream_agent(kb, messages, api_key, base_url, model):
                if ev == "status":
                    yield _sse("status", {"text": payload})
                elif ev == "meta":
                    yield _sse("meta", payload)
                elif ev == "delta":
                    emitted = True
                    yield _sse("delta", {"text": payload})
                elif ev == "notice":
                    yield _sse("notice", payload)
                elif ev == "replace":
                    yield _sse("replace", {"text": payload})
            yield _sse("done", {})
            return
        except Exception as exc:  # 网络/额度/工具异常
            if emitted:
                yield _sse("notice", {"message": f"回答中断（{type(exc).__name__}），请重试。"})
                yield _sse("done", {})
                return
            yield _sse("notice", {"message": f"模型不可用（{type(exc).__name__}），已切换本地知识库。"})

    t0 = time.time()
    offline = llm.offline_answer(kb, query, lang)
    intent = offline["intent"]

    # 葡语：有模型时翻译策展内容；没有模型时退回英文并说明
    if lang == "pt":
        if use_llm:
            yield _sse("meta", {
                "intent": intent, "sources": offline.get("sources", []),
                "followups": [], "engine": "本地内容 + 葡萄牙语翻译",
                "elapsed": round(time.time() - t0, 2), "map": offline.get("map"),
            })
            try:
                for delta in llm.stream_translate(offline["answer"], "Portuguese", api_key, base_url, model):
                    yield _sse("delta", {"text": delta})
            except Exception:
                for piece in _chunks(offline["answer"]):
                    yield _sse("delta", {"text": piece})
                yield _sse("notice", {"message": "A tradução automática falhou; a mostrar inglês."})
            yield _sse("done", {})
            return
        yield _sse("meta", {
            "intent": intent, "sources": offline.get("sources", []),
            "followups": offline.get("followups", []), "engine": "本地内容（英文）",
            "elapsed": round(time.time() - t0, 2), "map": offline.get("map"),
        })
        for piece in _chunks(offline["answer"]):
            yield _sse("delta", {"text": piece})
        yield _sse("notice", {"message": "Portuguese output needs a language model key; showing English for now."})
        yield _sse("done", {})
        return

    # 路线 / 定位导航 / 深度讲解 / 人流 / 民生：走确定性内容，不交给模型改写
    if intent in ("route", "navigate", "deep", "crowd", "life") or lang != "zh" or not use_llm:
        engine = "规则规划器" if intent == "route" else (
            "本地知识库（离线）" if not use_llm else "本地策展内容"
        )
        yield _sse("meta", {
            "intent": intent, "sources": offline.get("sources", []),
            "followups": offline.get("followups", []), "engine": engine,
            "elapsed": round(time.time() - t0, 2),
            "map": offline.get("map"),
        })
        for piece in _chunks(offline["answer"]):
            yield _sse("delta", {"text": piece})
            time.sleep(0.008)
        if offline.get("fallback"):
            yield _sse("notice", {"message": "This topic is not translated yet; the Chinese answer is shown."})
        yield _sse("done", {})
        return

    passages = kb.search(query, k=4)

    if not passages or passages[0][1] < llm.MIN_SCORE or coverage(query, passages[0][0].text) < 0.3:
        # 检索不到就交给模型也容易编，直接走离线兜底
        yield _sse("meta", {
            "intent": offline["intent"], "sources": offline["sources"],
            "followups": offline["followups"], "engine": "本地知识库（检索无结果，已兜底）",
            "elapsed": round(time.time() - t0, 2),
        })
        for piece in _chunks(offline["answer"]):
            yield _sse("delta", {"text": piece})
            time.sleep(0.01)
        yield _sse("done", {})
        return

    yield _sse("meta", {
        "intent": intent, "sources": llm._src_list(passages),
        "followups": llm._followups(intent), "engine": f"检索 + {model}",
        "elapsed": 0,
    })
    emitted = 0
    try:
        for delta in llm.stream_llm(messages, query, passages, api_key, base_url, model):
            emitted += 1
            yield _sse("delta", {"text": delta})
    except Exception as exc:  # 网络/额度/鉴权失败：无缝降级
        if emitted == 0:
            for piece in _chunks(offline["answer"]):
                yield _sse("delta", {"text": piece})
                time.sleep(0.01)
            yield _sse("notice", {"message": f"大模型不可用（{type(exc).__name__}），已切换本地知识库回答。"})
        else:
            yield _sse("notice", {"message": "网络中断，回答可能不完整。"})
    yield _sse("done", {})


async def chat(request):
    body = await request.json()
    return StreamingResponse(
        iterate_in_threadpool(_stream(body)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def path(request):
    """真实步行路线：代理 OSRM（免 Key），失败时前端退回直线。"""
    body = await request.json()
    origin, dest = body.get("origin"), body.get("dest")
    if not origin or not dest:
        return JSONResponse({"ok": False, "error": "缺少起终点"})
    key = (round(origin[0], 5), round(origin[1], 5), round(dest[0], 5), round(dest[1], 5))
    if key in _PATH_CACHE:
        return JSONResponse({"ok": True, "coords": _PATH_CACHE[key]})
    url = (f"https://router.project-osrm.org/route/v1/foot/"
           f"{origin[1]},{origin[0]};{dest[1]},{dest[0]}?overview=full&geometries=geojson")
    try:
        raw = urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": "MacauHeritageDemo/1.0"}),
            timeout=8,
        ).read()
        coords = json.loads(raw)["routes"][0]["geometry"]["coordinates"]
        if len(_PATH_CACHE) > 200:
            _PATH_CACHE.clear()
        _PATH_CACHE[key] = coords
        return JSONResponse({"ok": True, "coords": coords})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]})


async def testkey(request):
    body = await request.json()
    cfg = _env()
    key = (body.get("api_key") or cfg["api_key"] or "").strip()
    base = (body.get("base_url") or cfg["base_url"] or "https://api.deepseek.com").rstrip("/")
    model = body.get("model") or cfg["model"] or "deepseek-chat"
    if not key:
        return JSONResponse({"ok": False, "error": "还没有填 API Key"})
    from . import agent as agent_mod

    try:
        data = agent_mod._post_json(
            base + "/chat/completions",
            {"model": model, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1},
            key,
            timeout=20,
        )
        return JSONResponse({"ok": True, "model": data.get("model") or model})
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:200]
        return JSONResponse({"ok": False, "error": f"HTTP {exc.code}：{detail}"})
    except Exception as exc:  # 网络/DNS/超时
        return JSONResponse({"ok": False, "error": f"{type(exc).__name__}：{exc}"})


# -------------------------------------------------------------------- 组装
async def index(request):
    return FileResponse(WEB / "index.html")


def create_app() -> Starlette:
    routes = [
        Route("/", index),
        Route("/api/health", health),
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
        Route("/api/path", path, methods=["POST"]),
        Route("/api/testkey", testkey, methods=["POST"]),
        Mount("/static", StaticFiles(directory=str(WEB)), name="static"),
    ]
    return Starlette(routes=routes)
