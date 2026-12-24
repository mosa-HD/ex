"""Tests for the deterministic conversion engine."""

from __future__ import annotations

import unittest

from app.engine import Converter, convert
from app.knowledge import NONCONVERTIBLE, canonical_answers


class CanonicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.converter = Converter()
        cls.canonical = canonical_answers()

    def test_all_canonical_answers_are_returned(self) -> None:
        self.assertEqual(len(self.canonical), 100)
        for row in self.canonical:
            result = self.converter.convert(row["题目"])
            self.assertEqual(result["query"], row["查询语句"], row["题号"])
            self.assertEqual(result["rule_id"], f"canonical-{row['题号']}")
            self.assertEqual(result["confidence"], 1.0)
            self.assertEqual(result["convertible"], row["可转换"])
            self.assertEqual(
                result["matched_question"]["题号"],
                row["题号"],
            )

    def test_nonconvertible_questions_use_fixed_phrase(self) -> None:
        fixed = [row for row in self.canonical if row["查询语句"] == NONCONVERTIBLE]
        self.assertEqual([row["题号"] for row in fixed], [
            "M091-S009",
            "M092-S007",
            "M093-S004",
            "M094-S004",
            "M095-S010",
        ])
        for row in fixed:
            result = self.converter.convert(row["题目"])
            self.assertFalse(result["convertible"])
            self.assertEqual(result["query"], NONCONVERTIBLE)

    def test_whitespace_and_fullwidth_normalisation(self) -> None:
        result = self.converter.convert("  请查询 IP 地址为 20.247.40.92 的资产。  ")
        self.assertEqual(result["query"], 'ip="20.247.40.92"')
        result = self.converter.convert("请查询 IP 地址为 20.247.40.92 的资产。")
        self.assertTrue(result["convertible"])
        # NFKC normalises full-width punctuation in a generic phrase.
        result = self.converter.convert("搜索开放 ８０８０ 端口的资产")
        self.assertEqual(result["query"], 'port="8080"')

    def test_stats(self) -> None:
        stats = self.converter.stats()
        self.assertEqual(stats["total"], 100)
        self.assertEqual(stats["convertible"], 95)
        self.assertEqual(stats["non_convertible"], 5)
        self.assertEqual(sum(stats["categories"].values()), 100)
        self.assertEqual(stats["categories"]["不可转换"], 5)


class RuleFallbackTests(unittest.TestCase):
    def assertQuery(self, text: str, expected: str) -> None:
        result = convert(text)
        self.assertTrue(result["convertible"], result)
        self.assertEqual(result["query"], expected)

    def test_simple_rules(self) -> None:
        self.assertQuery("搜索开放 8080 端口的资产", 'port="8080"')
        self.assertQuery("请查询 10.0.0.0/24 网段内的资产", 'ip="10.0.0.0/24"')
        self.assertQuery("查询美国的 SSH 服务", 'country="US" && protocol="ssh"')
        self.assertQuery("搜索主域为 example.com 的资产", 'domain="example.com"')
        self.assertQuery("找日本的 Grafana 资产", 'country="JP" && app="Grafana"')
        self.assertQuery("搜索厦门市 80 端口且状态码为 200 的资产", 'port="80" && city="Xiamen" && status_code="200"')
        self.assertQuery("搜索标题包含 Welcome 的资产", 'title="Welcome"')
        self.assertQuery("查询正文包含 login 的资产", 'body="login"')
        self.assertQuery("搜索响应头包含 Server 的资产", 'header="Server"')
        self.assertQuery("搜索开放 80 或 443 端口的资产", '(port="80" || port="443")')

    def test_refusals(self) -> None:
        cases = [
            "搜索开放 70001 端口的资产",
            "搜索地址为 1.2.3.4.5 的资产",
            "帮我查最安全的网站",
            "找出正在运行的容器内存使用率超过 80% 的服务器",
            'country="US" && country!="US"',
            "国家代码必须等于 US，同时国家代码又必须不等于 US",
        ]
        for text in cases:
            result = convert(text)
            self.assertFalse(result["convertible"], text)
            self.assertEqual(result["query"], NONCONVERTIBLE, text)

    def test_unknown_is_refused(self) -> None:
        for text in ("", "   ", "帮我看看这个网站好不好", "搜索所有资产"):
            result = convert(text)
            self.assertFalse(result["convertible"], text)
            self.assertEqual(result["query"], NONCONVERTIBLE, text)


if __name__ == "__main__":
    unittest.main()
