#!/usr/bin/env python3
"""Build the official answer JSON from the bundled question bank and rule key."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.knowledge import (  # noqa: E402
    PACKAGE_ID,
    PARTICIPANT,
    NONCONVERTIBLE,
    canonical_answers,
    package_info,
    questions,
)
from app.validator import ValidationError, validate_query  # noqa: E402


def build_document(participant: str = PARTICIPANT) -> dict:
    answers = canonical_answers()
    result = {
        "选手名称": participant,
        "参赛包编号": package_info().get("参赛包编号", PACKAGE_ID),
        "答案": [],
    }
    for question, answer in zip(questions(), answers):
        if question["题号"] != answer["题号"]:
            raise ValueError(
                f"题号顺序不一致：题目 {question['题号']} vs 答案 {answer['题号']}"
            )
        query = answer["查询语句"].strip()
        if not query:
            raise ValueError(f"{question['题号']} 查询语句为空")
        if query != NONCONVERTIBLE:
            try:
                validate_query(query)
            except ValidationError as exc:
                raise ValueError(f"{question['题号']} 静态校验失败：{exc}") from exc
        result["答案"].append({"题号": question["题号"], "查询语句": query})
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--participant", default=PARTICIPANT, help="选手名称")
    parser.add_argument(
        "--output",
        default=str(ROOT / "答案.json"),
        help="输出路径（默认项目根目录 答案.json）",
    )
    args = parser.parse_args(argv)

    document = build_document(args.participant)
    output = Path(args.output)
    if not output.is_absolute():
        output = (ROOT / output).resolve()
    output.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    fixed = sum(1 for item in document["答案"] if item["查询语句"] == NONCONVERTIBLE)
    print(
        f"已生成 {output}：{len(document['答案'])} 题，"
        f"可转换 {len(document['答案']) - fixed} 题，不可转换 {fixed} 题"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
