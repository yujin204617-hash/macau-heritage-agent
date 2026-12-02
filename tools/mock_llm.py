"""本地 mock 的 OpenAI 兼容接口，用来在没有真实 Key 的情况下测试 agent 循环。

启动：python tools/mock_llm.py
然后 stream_agent(..., base_url="http://127.0.0.1:8899")
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode("utf-8"))
        msgs = body.get("messages", [])
        has_tool = any(m.get("role") == "tool" for m in msgs)

        if not has_tool:
            # 第一步：根据用户问题返回不同的 tool_call
            user = ""
            for m in reversed(msgs):
                if m.get("role") == "user":
                    user = m.get("content") or ""
                    break
            if "怎么去" in user or "多远" in user:
                fn, args = "get_route", {"origin": "妈阁庙", "destination": "大三巴"}
            elif "路线" in user:
                fn, args = "plan_itinerary", {"theme": "世遗精华", "days": 1, "pace": "标准"}
            elif "人多" in user or "少" in user:
                fn, args = "get_crowd", {}
            else:
                fn, args = "get_heritage", {"name": "大三巴牌坊"}
            resp = {
                "id": "mock-1", "object": "chat.completion",
                "choices": [{"index": 0, "message": {
                    "role": "assistant", "content": None,
                    "tool_calls": [{
                        "id": "call_1", "type": "function",
                        "function": {"name": fn, "arguments": json.dumps(args, ensure_ascii=False)},
                    }],
                }, "finish_reason": "tool_calls"}],
            }
            raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        # 第二步：流式输出（按工具类型给不同的回答）
        tool_payload = ""
        for m in msgs:
            if m.get("role") == "tool":
                tool_payload = m.get("content") or ""
        if '"distance_m"' in tool_payload:
            text = ("从妈阁庙走过去大概 1.6 公里，慢慢走 28 分钟。沿路会经过亚婆井前地、圣老楞佐堂、郑家大屋，"
                    "不必每个都进，挑一个进去十五分钟，这段路就有节奏了。\n\n"
                    "不想走的话，巴士 18 分钟左右；打车 9 分钟，不过这段距离打车不太划算。"
                    "到了大三巴，下午是人最多的时候，想拍空景就 8 点半前到。")
        elif '"passages"' in tool_payload:
            text = ("澳门的非遗不是一个清单，而是还在发生的事。粤剧、凉茶、神像雕刻、土生葡菜，"
                    "每一项背后都有人靠它吃饭、有人靠它认自己。\n\n"
                    "如果你想现场感受，凉茶铺和饼家是最容易走进去的；粤剧和神功戏要看节庆档期。"
                    "要我从里面挑一项，给你讲讲它是怎么传下来的吗？")
        elif '"rules"' in tool_payload:
            text = ("在澳门，最容易被忽略的是靠左行驶——过马路先看右边。\n\n"
                    "另外几件事：巴士上不要饮食、不要外放；室内公共场所禁烟；庙里脱帽、不踩门槛、不对神像开闪光灯。"
                    "这些不是规矩多，是这座城很密，大家靠这些默契过日子。")
        elif '"hot"' in tool_payload:
            text = ("现在最挤的是大三巴、议事亭前地、玫瑰堂这一线，11 点到 4 点基本人贴人。\n\n"
                    "想安静，往郑家大屋、卢家大屋、圣若瑟修院走，室内凉快、人也少；"
                    "傍晚可以去东望洋看日落，或者去十月初五日街，那里几乎没游客。"
                    "冷点不是空景点，是有人住的街区，进去的时候轻一点。")
        else:
            text = ("大三巴其实是圣保禄教堂烧剩下的一面墙——1835 年那场火之后，教堂和学院都没了，"
                    "只留下这面五层高的花岗石立面。\n\n"
                    "你站在下面可以找三个细节：第三层的「圣母踏龙头」汉字、顶上的铜鸽，"
                    "还有绕到背面能看到的扶壁和墓室。官方讲它是中西交融，学者更愿意说这是巴洛克的本土化，"
                    "而住在附近的人提到它，第一反应往往是「人太多」。\n\n"
                    "想拍空景就 8 点半前到；或者我按「人少」给你排一条从妈阁走过来的路线？")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        for i in range(0, len(text), 8):
            chunk = {"choices": [{"index": 0, "delta": {"content": text[i:i + 8]}}]}
            self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
            self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8899), Handler).serve_forever()
