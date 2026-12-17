"""Anonymous public demo. One explicit request reserves one provider call."""
import hashlib
import os
import re
import secrets
import time

from redis import Redis

from . import agent, guide, llm
from .chat import _sse

KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
URL = os.getenv("QUOTA_REDIS_URL", "")
DB = Redis.from_url(URL, socket_timeout=2, socket_connect_timeout=2) if URL else None
PERSONAL, TOTAL = 5, 100
COOKIE = "__Host-macau-visitor"
SCRIPT = """
local mine = tonumber(redis.call('GET', KEYS[1]) or '0')
local total = tonumber(redis.call('GET', KEYS[2]) or '0')
local allowed = 0
if ARGV[1] == '1' and mine < tonumber(ARGV[2]) and total < tonumber(ARGV[3]) then
    total = redis.call('INCR', KEYS[2])
    redis.call('EXPIREAT', KEYS[2], ARGV[4])
    mine = redis.call('INCR', KEYS[1])
    redis.call('EXPIREAT', KEYS[1], ARGV[4])
    allowed = 1
end
return {mine, total, allowed}
"""


def visitor(request):
    value = request.cookies.get(COOKIE, "")
    return value if re.fullmatch("[a-f0-9]{32}", value) else secrets.token_hex(16)


def quota(uid, reserve=False):
    unavailable = {"enabled": False, "remaining": 0, "limit": PERSONAL}
    if DB is None or (reserve and not KEY):
        return unavailable, False
    day = (int(time.time()) + 28800) // 86400
    end = (day + 1) * 86400 - 28800
    prefix = f"macau:{day}:"
    user = hashlib.sha256((prefix + uid).encode()).hexdigest()
    try:
        mine, total, allowed = DB.eval(SCRIPT, 2, prefix + user, prefix + "all",
                                       int(reserve), PERSONAL, TOTAL, end)
    except Exception:
        return unavailable, False
    return {"enabled": bool(KEY), "storage": True, "remaining": max(0, PERSONAL - mine), "limit": PERSONAL,
            "full": total >= TOTAL, "reset": end}, bool(allowed)


def explain(kb, body, uid, cancelled):
    msgs = [{"role": m["role"], "content": m["content"][:3000]} for m in body["messages"][-10:] if isinstance(m, dict)
            and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
    if not msgs or msgs[-1]["role"] != "user":
        return
    question, local = guide.prepare(kb, msgs, body.get("itinerary"))
    if not question or len(question) > 600:
        yield _sse("notice", {"message": "深度讲解限 600 字，本次使用知识库，不扣次数。"})
        return
    result = local or llm.offline_answer(kb, question)
    if result["intent"] in {"unknown", "greeting", "route", "navigate", "clarify", "hours", "crowd", "faq", "capability"} or not result.get("sources"):
        yield _sse("notice", {"message": "本次由知识库直接处理，不扣 DeepSeek 次数。"})
        return
    evidence = result["answer"][:2600]
    if cancelled and cancelled.is_set():
        return
    status, allowed = quota(uid, True)
    yield _sse("quota", status)
    if not allowed:
        reason = "今日全站额度已用完" if status.get("full") else "本浏览器今日额度已用完"
        if not status["enabled"]:
            reason = "深度讲解暂不可用"
        yield _sse("notice", {"message": reason + "，继续使用知识库。"})
        return
    yield _sse("status", {"text": "DeepSeek 正在根据资料整理讲解…"})
    payload = {"model": "deepseek-flash", "thinking": {"type": "disabled"}, "max_tokens": 600,
               "messages": [
                   {"role": "system", "content": "你是澳门文化导览员小澳。仅依据给定资料回答，先直接回答问题，再给现场观察建议。区分传说与史实，不增添数字，不编造实时信息。资料不足时明确说明。纯中文，不超过300字，无需生成链接和引文编号。"},
                   {"role": "user", "content": "问题：" + question + "\n参考资料：\n" + evidence}]}
    try:
        choice = agent._post_json("https://api.deepseek.com/chat/completions", payload, KEY, timeout=24)["choices"][0]
        answer = choice["message"]["content"].strip()
        if not answer or choice.get("finish_reason") != "stop" or agent.audit(answer, evidence, kb.sites):
            raise ValueError("unverified")
    except Exception:
        yield _sse("notice", {"message": "DeepSeek 请求未完成或校验未通过。本次已计入额度，以下为知识库回答。"})
        return
    yield _sse("meta", {"intent": result["intent"], "sources": result["sources"],
                        "followups": result.get("followups", []), "engine": "DeepSeek Flash",
                        "trace": ["检索澳门导览资料", "DeepSeek 讲解", "核对数字"]})
    yield _sse("delta", {"text": answer})
    yield _sse("done", {})
