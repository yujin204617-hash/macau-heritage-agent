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

from .chat import _env, stream
from .kb import KnowledgeBase
from .planner import THEMES, build_route

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
kb = KnowledgeBase()


def sse_body(body: dict) -> str:
    return "".join(stream(kb, body, _env()))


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
