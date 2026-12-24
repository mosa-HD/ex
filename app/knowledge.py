"""Data access helpers for the bundled question bank and answer key."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

NONCONVERTIBLE = "该需求不能直接转换为FOFA搜索语句"
PARTICIPANT = "huang"
PACKAGE_ID = "pkg-08e82c8d"


def _load(name: str) -> Any:
    with (DATA_DIR / name).open("r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=1)
def questions() -> list[dict[str, str]]:
    """The 100 competition questions, in template order."""
    return _load("questions.json")


@lru_cache(maxsize=1)
def canonical_answers() -> list[dict[str, Any]]:
    """Reviewed answers for the 100 questions with category metadata."""
    return _load("canonical_answers.json")


@lru_cache(maxsize=1)
def answer_template() -> dict[str, Any]:
    """The official blank answer template."""
    return _load("answer_template.json")


@lru_cache(maxsize=1)
def package_info() -> dict[str, Any]:
    """Competition package metadata."""
    return _load("package.json")


@lru_cache(maxsize=1)
def fofa_fields() -> dict[str, dict[str, Any]]:
    """Subset of official FOFA query fields used by the validator and UI."""
    return _load("fofa_fields.json")


def answer_document() -> dict[str, Any]:
    """Build the submission document in the official template shape."""
    return {
        "选手名称": PARTICIPANT,
        "参赛包编号": PACKAGE_ID,
        "答案": [
            {"题号": item["题号"], "查询语句": item["查询语句"]}
            for item in canonical_answers()
        ],
    }


def question_rows() -> list[dict[str, Any]]:
    """Questions merged with their canonical answer and metadata."""
    rows: list[dict[str, Any]] = []
    for question, answer in zip(questions(), canonical_answers()):
        rows.append(
            {
                "题号": question["题号"],
                "题目": question["自然语言输入"],
                "查询语句": answer["查询语句"],
                "可转换": answer["可转换"],
                "分类": answer["分类"],
            }
        )
    return rows
