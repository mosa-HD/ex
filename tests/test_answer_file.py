"""End-to-end checks for the submitted answer file."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.knowledge import NONCONVERTIBLE, PACKAGE_ID, PACKAGE_ID as EXPECTED_PACKAGE

ROOT = Path(__file__).resolve().parent.parent
ANSWER_PATH = ROOT / "答案.json"


class AnswerFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = ANSWER_PATH.read_bytes()
        cls.document = json.loads(cls.raw.decode("utf-8-sig"))
        cls.questions = json.loads((ROOT / "data" / "questions.json").read_text(encoding="utf-8"))
        cls.template = json.loads((ROOT / "data" / "answer_template.json").read_text(encoding="utf-8"))
        cls.canonical = json.loads((ROOT / "data" / "canonical_answers.json").read_text(encoding="utf-8"))

    def test_file_size_and_encoding(self) -> None:
        self.assertLess(len(self.raw), 8 * 1024 * 1024)
        self.raw.decode("utf-8-sig")

    def test_top_level_fields(self) -> None:
        self.assertEqual(set(self.document), {"选手名称", "参赛包编号", "答案"})
        self.assertEqual(self.document["选手名称"], "huang")
        self.assertEqual(self.document["参赛包编号"], PACKAGE_ID)
        self.assertEqual(EXPECTED_PACKAGE, "pkg-08e82c8d")
        self.assertEqual(self.document["参赛包编号"], self.template["参赛包编号"])

    def test_question_coverage_and_order(self) -> None:
        answers = self.document["答案"]
        self.assertEqual(len(answers), 100)
        expected_ids = [item["题号"] for item in self.questions]
        template_ids = [item["题号"] for item in self.template["答案"]]
        actual_ids = [item["题号"] for item in answers]
        self.assertEqual(expected_ids, template_ids)
        self.assertEqual(actual_ids, expected_ids)
        self.assertEqual(len(set(actual_ids)), 100)

    def test_answer_entries(self) -> None:
        answers = self.document["答案"]
        canonical = {item["题号"]: item for item in self.canonical}
        fixed_count = 0
        for item in answers:
            self.assertEqual(set(item), {"题号", "查询语句"})
            query = item["查询语句"]
            self.assertIsInstance(query, str)
            self.assertTrue(query.strip())
            self.assertNotIn("\n", query)
            self.assertEqual(query, canonical[item["题号"]]["查询语句"])
            if query == NONCONVERTIBLE:
                fixed_count += 1
        self.assertEqual(fixed_count, 5)
        self.assertEqual(
            [item["题号"] for item in answers if item["查询语句"] == NONCONVERTIBLE],
            ["M091-S009", "M092-S007", "M093-S004", "M094-S004", "M095-S010"],
        )

    def test_specific_reviewed_answers(self) -> None:
        mapping = {item["题号"]: item["查询语句"] for item in self.document["答案"]}
        self.assertEqual(mapping["M005-S004"], 'host="vpn" && type="subdomain" && is_domain=true')
        self.assertEqual(
            mapping["M046-S013"],
            'country="CN" && region!="HK" && region!="MO" && region!="TW" && type="subdomain" && is_domain=false',
        )
        self.assertEqual(
            mapping["M098-S001"],
            'host=".gov.cn." && domain!="gov.cn"',
        )
        self.assertEqual(mapping["M100-S001"],
            'cert.issuer.cn="ZeroSSL ECC DV SSL CA 2" && cert.sn="132577581667764526475870473477991557894"',
        )


if __name__ == "__main__":
    unittest.main()
