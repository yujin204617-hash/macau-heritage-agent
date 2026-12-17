"""两种 HTTP 服务共用的对话协议与本地回退。"""
import json
import os
from pathlib import Path

from . import agent, guide, llm

ROOT = Path(__file__).resolve().parent.parent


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


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream(kb, body, cfg, cancelled=None):
    messages = [{"role": m["role"], "content": m["content"][:3000]}
                for m in (body.get("messages") or [])[-10:]
                if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                and isinstance(m.get("content"), str)]
    if not messages or messages[-1]["role"] != "user" or not messages[-1]["content"].strip():
        yield _sse("error", {"message": "请输入问题"})
        return
    key = (body.get("api_key") or cfg["api_key"]).strip()
    base = (body.get("base_url") if body.get("api_key") else None) or cfg["base_url"]
    model = body.get("model") or cfg["model"]
    online = key and body.get("mode") != "offline"
    lang = (body.get("lang") or "zh").lower()
    raw = messages[-1]["content"].strip()
    query, local = guide.prepare(kb, messages, body.get("itinerary")) if lang == "zh" else (raw, None)
    trace = ["沿用上文地点或时间"] if query != raw else []
    if local and local.get("plan", {}).get("memory"):
        trace.append("已检查站点顺序、排除地点、时长与跨日冲突")
    if lang == "zh" and not local and llm.detect_intent(query) == "route":
        local = llm.offline_answer(kb, query)
    if online and lang == "zh" and not local and not llm._is_overview(query):
        messages[-1]["content"] = query
        try:
            for event, data in agent.stream_agent(kb, messages, key, base, model, cancelled):
                if event == "meta":
                    data["trace"] = trace + data["trace"] + ["核对数字和引用编号"]
                yield _sse(event, {"text": data} if isinstance(data, str) else data)
            yield _sse("done", {})
            return
        except Exception as exc:
            trace.append("在线流程中止 · " + type(exc).__name__)
            yield _sse("notice", {"message": "在线查询未完成或证据不足，已切换到本地资料。"})
    result = local or llm.offline_answer(kb, query, lang)
    intent = result["intent"]
    engine = "规则规划器" if intent == "route" else "本地知识库（离线）"
    trace.append({"route": "生成时间轴并估算步行", "faq": "匹配实用问答", "compare": "对照地点档案",
                  "crowd": "查询常见人流", "unknown": "资料不足", "navigate": "估算两地距离",
                  "general": "检索知识库段落"}.get(intent, "读取本地资料"))
    answer = result["answer"]
    if lang == "pt":
        if online:
            try:
                text = "".join(llm.stream_translate(answer, "Portuguese", key, base, model))
                if not text.strip():
                    raise ValueError
                answer, engine = text, "Tradução automática"
            except Exception:
                yield _sse("notice", {"message": "Tradução indisponível. A mostrar a versão local."})
        else:
            yield _sse("notice", {"message": "Portuguese translation requires a model. Showing local content."})
    yield _sse("meta", {"intent": intent, "trace": trace, "sources": result.get("sources", []),
                        "followups": result.get("followups", []) if lang == "zh" else [],
                        "map": result.get("map"), "plan": result.get("plan"), "engine": engine})
    yield _sse("delta", {"text": answer})
    yield _sse("done", {})
