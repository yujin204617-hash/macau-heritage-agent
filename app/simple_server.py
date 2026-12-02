"""无依赖备用服务器：只用 Python 标准库。

为什么需要它
------------
正式环境用 Starlette + Uvicorn，体验更好（SSE 逐字输出）。但如果换一台没装
过任何第三方包的电脑，`python run.py` 仍然应该能跑起来。这个文件就是兜底：
同样的 API、同样的前端，只是把流式响应改成一次性返回。

它不是「另一套系统」：知识库、检索、应答、路线规划全部复用 app/ 下的模块，
只有 HTTP 这一层换了实现，所以两边行为一致。
"""

from __future__ import annotations

import json
import mimetypes
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import llm
from .kb import KnowledgeBase
from .planner import THEMES, build_route

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
kb = KnowledgeBase()


def _env() -> dict:
    cfg = {"api_key": "", "base_url": "https://api.deepseek.com", "model": "deepseek-chat"}
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if k.strip() == "DEEPSEEK_API_KEY":
                cfg["api_key"] = v
            elif k.strip() == "DEEPSEEK_BASE_URL":
                cfg["base_url"] = v
            elif k.strip() == "DEEPSEEK_MODEL":
                cfg["model"] = v
    return cfg


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def sse_body(body: dict) -> str:
    """一次性生成完整的 SSE 文本（备用服务器不做流式）。"""
    messages = body.get("messages") or []
    query = (messages[-1]["content"] if messages else "").strip()
    if not query:
        return _sse("error", {"message": "请输入问题"})

    cfg = _env()
    api_key = (body.get("api_key") or cfg["api_key"] or "").strip()
    use_llm = bool(api_key) and body.get("mode", "auto") != "offline"

    offline = llm.offline_answer(kb, query, (body.get("lang") or "zh").lower())
    intent = offline["intent"]
    lang = (body.get("lang") or "zh").lower()

    if lang == "pt":
        out = _sse("meta", {"intent": intent, "sources": offline.get("sources", []),
                            "followups": [], "engine": "本地内容 + 葡萄牙语翻译" if use_llm else "本地内容（英文）",
                            "map": offline.get("map")})
        if use_llm:
            try:
                text = "".join(llm.stream_translate(offline["answer"], "Portuguese", api_key,
                                                    body.get("base_url") or cfg["base_url"],
                                                    body.get("model") or cfg["model"]))
                return out + _sse("delta", {"text": text}) + _sse("done", {})
            except Exception:
                pass
        out += _sse("delta", {"text": offline["answer"]})
        out += _sse("notice", {"message": "Portuguese output needs a language model key; showing English for now."})
        return out + _sse("done", {})

    if intent in ("route", "navigate", "deep", "crowd", "life") or lang != "zh" or not use_llm:
        out = _sse("meta", {"intent": intent, "sources": offline.get("sources", []),
                            "followups": offline.get("followups", []),
                            "engine": "本地知识库（离线）", "map": offline.get("map")})
        return out + _sse("delta", {"text": offline["answer"]}) + _sse("done", {})

    passages = kb.search(query, k=4)
    if use_llm and passages and passages[0][1] >= llm.MIN_SCORE:
        out = _sse("meta", {"intent": intent, "sources": llm._src_list(passages),
                            "followups": llm._followups(intent), "engine": "检索 + 大模型"})
        try:
            text = "".join(llm.stream_llm(messages, query, passages, api_key,
                                          body.get("base_url") or cfg["base_url"],
                                          body.get("model") or cfg["model"]))
            return out + _sse("delta", {"text": text}) + _sse("done", {})
        except Exception as exc:  # 大模型失败：退回本地
            out += _sse("notice", {"message": f"大模型不可用（{type(exc).__name__}），已切换本地知识库回答。"})
            return out + _sse("delta", {"text": offline["answer"]}) + _sse("done", {})

    out = _sse("meta", {"intent": offline["intent"], "sources": offline["sources"],
                        "followups": offline["followups"], "engine": "本地知识库（离线）"})
    return out + _sse("delta", {"text": offline["answer"]}) + _sse("done", {})


class Handler(BaseHTTPRequestHandler):
    server_version = "MacauHeritage/1.0"

    def log_message(self, fmt, *args):  # 安静一点
        pass

    # ---------------------------------------------------------------- 工具
    def _json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return {}

    def _file(self, path: Path):
        if not path.exists() or not path.is_file():
            self.send_error(404)
            return
        raw = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    # ---------------------------------------------------------------- 路由
    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._file(WEB / "index.html")
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            safe = (WEB / rel).resolve()
            if WEB.resolve() not in safe.parents:
                return self.send_error(403)
            return self._file(safe)
        if path == "/api/health":
            cfg = _env()
            return self._json({"ok": True, "kb": kb.stats_of(),
                               "llm": "api" if cfg["api_key"] else "offline",
                               "model": cfg["model"]})
        if path == "/api/kb":
            return self._json(kb.stats_of())
        if path == "/api/sites":
            return self._json(kb.sites)
        if path == "/api/food":
            return self._json(kb.food)
        if path == "/api/ich":
            return self._json(kb.ich)
        if path == "/api/issues":
            return self._json(kb.policies)
        if path == "/api/stats":
            return self._json(kb.stats)
        if path == "/api/themes":
            return self._json({k: {"desc": v["desc"]} for k, v in THEMES.items()})
        if path == "/api/deep":
            return self._json([{"id": d["id"], "name": d["name"], "hook": d.get("hook", "")} for d in kb.deep])
        if path.startswith("/api/deep/"):
            d = kb.deep_by_id.get(path[len("/api/deep/"):])
            return self._json(d) if d else self.send_error(404)
        if path == "/api/life":
            return self._json({"streets": kb.streets, "customs": kb.customs,
                               "memory": kb.memory, "transport": kb.transport})
        if path == "/api/storylines":
            return self._json(kb.storylines)
        if path == "/api/scholars":
            return self._json(kb.scholars)
        if path == "/api/quiz":
            from .quiz import build_quiz
            return self._json(build_quiz(kb))
        return self.send_error(404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        body = self._body()
        if path == "/api/chat":
            raw = sse_body(body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(raw)
            return
        if path == "/api/route":
            plan = build_route(
                kb,
                theme=body.get("theme", "世遗精华"),
                days=float(body.get("days", 1)),
                pace=body.get("pace", "标准"),
                start_time=body.get("start_time") or None,
            )
            return self._json(plan)
        if path == "/api/search":
            q = (body.get("q") or "").strip()
            hits = kb.search(q, k=int(body.get("k", 5)))
            return self._json([{"passage": p.to_dict(), "score": s} for p, s in hits])
        return self.send_error(404)


def serve(host: str = "127.0.0.1", port: int = 8848) -> None:
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"  [备用模式] 标准库服务器已启动：http://{host}:{port}")
    httpd.serve_forever()
