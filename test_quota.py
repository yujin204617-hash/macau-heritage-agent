"""Run with unittest, httpx and fakeredis[lua]. No provider calls."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import fakeredis
from starlette.testclient import TestClient
from app import public_ai as ai, server


class QuotaTests(unittest.TestCase):
    def setUp(self):
        for obj, name, value in [(ai, "KEY", "test"), (ai, "DB", fakeredis.FakeRedis())]:
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        post = patch.object(ai.agent, "_post_json")
        self.post = post.start()
        self.addCleanup(post.stop)
        self.post.return_value = {"choices": [{"finish_reason": "stop", "message": {"content": "大三巴牌坊"}}]}
        self.client = TestClient(server.create_app(), base_url="https://testserver")
        self.addCleanup(self.client.close)

    def ask(self, question="详细讲讲大三巴", enabled=True):
        return self.client.post("/api/chat", json={"deepseek": enabled, "lang": "zh",
            "messages": [{"role": "user", "content": question}]}).text

    def test_browser(self):
        self.assertNotIn("DeepSeek Flash", self.ask())
        self.assertEqual(self.client.get("/api/quota").json()["remaining"], 5)
        self.ask("你好")
        self.ask(enabled=False)
        self.post.assert_not_called()
        for i in range(5):
            answer = self.ask()
            self.assertIn("DeepSeek Flash", answer)
            self.assertEqual(answer.count("event: done"), 1)
        self.assertIn("额度已用完", self.ask())
        self.assertEqual(self.post.call_count, 5)
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/quota").json()["remaining"], 5)

    def test_no_cost_edits(self):
        self.client.get("/api/quota")
        req = dict(deepseek=True, lang="zh", messages=[dict(role="user",content="改成一个半小时，不去哪吒庙")],
                   itinerary=dict(minutes=150,required=["ruins-st-paul","na-tcha-temple"],start="11:00"))
        response = self.client.post("/api/chat",json=req).text
        self.assertIn('"minutes": 90',response)
        self.assertIn('"excluded": ["na-tcha-temple"]',response)
        self.assertIn("无法核实",self.ask("大三巴明天临时关闭吗？"))
        self.post.assert_not_called()
        self.assertEqual(self.client.get("/api/quota").json()["remaining"],5)

    def test_concurrent(self):
        with ThreadPoolExecutor(10) as pool:
            self.assertEqual(sum(pool.map(lambda i: ai.quota("same", True)[1], range(20))), 5)
            self.assertEqual(sum(pool.map(lambda i: ai.quota(str(i), True)[1], range(130))), 95)
        self.assertTrue(ai.quota("other")[0]["full"])

    def test_rollover(self):
        end = ai.quota("x", True)[0]["reset"]
        self.assertEqual(end % 86400, 16 * 3600)
        with patch.object(ai, "time") as clock:
            clock.time.return_value = end
            self.assertEqual(ai.quota("x")[0]["remaining"], 5)

    def test_outages(self):
        self.client.get("/api/quota")
        with patch.object(ai.DB, "eval", side_effect=TimeoutError):
            self.assertIn("暂不可用", self.ask())
        with patch.object(ai, "KEY", ""):
            self.assertFalse(self.client.get("/api/quota").json()["enabled"])
            self.ask()
        self.post.assert_not_called()
        self.post.side_effect = TimeoutError
        self.assertIn("已计入额度", self.ask())
        self.assertEqual(self.client.get("/api/quota").json()["remaining"], 4)
