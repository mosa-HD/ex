"""HTTP API smoke tests using an ephemeral server thread."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from app.server import Handler


def request(base: str, path: str, **kwargs):
    req = urllib.request.Request(base + path, **kwargs)
    with urllib.request.urlopen(req, timeout=5) as response:
        body = response.read()
        return response.status, response.headers, body


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)

    def get_json(self, path: str):
        status, headers, body = request(self.base, path)
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("Content-Type", ""))
        return json.loads(body.decode("utf-8"))

    def test_health_and_stats(self) -> None:
        health = self.get_json("/api/health")
        self.assertEqual(health["status"], "ok")
        stats = self.get_json("/api/stats")
        self.assertEqual(stats["stats"]["total"], 100)
        self.assertEqual(stats["stats"]["convertible"], 95)
        self.assertEqual(stats["stats"]["non_convertible"], 5)
        self.assertEqual(stats["参赛包编号"], "pkg-08e82c8d")

    def test_questions_search_and_filter(self) -> None:
        payload = self.get_json("/api/questions?limit=200")
        self.assertEqual(payload["total"], 100)
        self.assertEqual(len(payload["items"]), 100)
        self.assertEqual(payload["items"][0]["题号"], "M001-S009")
        search = self.get_json("/api/questions?q=" + urllib.parse.quote("江原道"))
        self.assertEqual(search["total"], 1)
        self.assertEqual(search["items"][0]["题号"], "M007-S007")
        fixed = self.get_json("/api/questions?convertible=false")
        self.assertEqual(fixed["total"], 5)
        detail = self.get_json("/api/questions/M098-S001")
        self.assertEqual(detail["查询语句"], 'host=".gov.cn." && domain!="gov.cn"')

    def test_convert_endpoint(self) -> None:
        payload = json.dumps({"text": "搜索开放 8080 端口的资产"}).encode("utf-8")
        status, _, body = request(
            self.base,
            "/api/convert",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        self.assertEqual(status, 200)
        result = json.loads(body.decode("utf-8"))
        self.assertEqual(result["query"], 'port="8080"')
        self.assertTrue(result["convertible"])

        payload = json.dumps({"text": "帮我查最安全的网站"}).encode("utf-8")
        _, _, body = request(
            self.base,
            "/api/convert",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        result = json.loads(body.decode("utf-8"))
        self.assertFalse(result["convertible"])
        self.assertEqual(result["query"], "该需求不能直接转换为FOFA搜索语句")

    def test_answers_download_and_static(self) -> None:
        doc = self.get_json("/api/answers")
        self.assertEqual(len(doc["答案"]), 100)
        status, headers, body = request(self.base, "/api/answers/download")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        status, headers, body = request(self.base, "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn("FOFA Query Assistant", body.decode("utf-8"))
        _, headers, body = request(self.base, "/static/app.js")
        self.assertIn("javascript", headers.get("Content-Type", ""))
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            request(self.base, "/api/not-exists")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
