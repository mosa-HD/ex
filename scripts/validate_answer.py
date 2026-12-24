#!/usr/bin/env python3
"""Validate the submission answer JSON structure and static FOFA syntax."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.knowledge import NONCONVERTIBLE, PACKAGE_ID  # noqa: E402
from app.validator import ValidationError, validate_query  # noqa: E402

MAX_BYTES = 8 * 1024 * 1024


def load_json(path: Path):
    raw = path.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError(f"文件超过 8 MB：{len(raw)} 字节")
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return json.loads(raw.decode("utf-8"))


def validate(answer_path: Path, questions_path: Path, template_path: Path) -> list[str]:
    errors: list[str] = []
    document = load_json(answer_path)
    questions = load_json(questions_path)
    template = load_json(template_path)

    if not isinstance(document, dict):
        return ["答案文件顶层必须是 JSON 对象"]
    expected_top = {"选手名称", "参赛包编号", "答案"}
    if set(document) != expected_top:
        errors.append(f"顶层字段应为 {sorted(expected_top)}，实际为 {sorted(document)}")
    if not isinstance(document.get("选手名称"), str) or not document.get("选手名称", "").strip():
        errors.append("选手名称必须是非空字符串")
    if document.get("参赛包编号") != PACKAGE_ID:
        errors.append(f"参赛包编号应为 {PACKAGE_ID}，实际为 {document.get('参赛包编号')!r}")
    if template.get("参赛包编号") != PACKAGE_ID:
        errors.append("答案模板中的参赛包编号与预期不一致")

    answers = document.get("答案")
    if not isinstance(answers, list):
        return errors + ["答案 字段必须是数组"]

    expected_ids = [item["题号"] for item in questions]
    template_ids = [item["题号"] for item in template.get("答案", [])]
    if expected_ids != template_ids:
        errors.append("题目.json 与答案模板题号顺序不一致（数据集自身问题）")
    actual_ids = [item.get("题号") for item in answers if isinstance(item, dict)]
    if len(answers) != len(expected_ids):
        errors.append(f"答案数量应为 {len(expected_ids)}，实际为 {len(answers)}")
    if len(set(actual_ids)) != len(actual_ids):
        errors.append("答案中存在重复题号")
    if actual_ids != expected_ids:
        missing = [qid for qid in expected_ids if qid not in actual_ids]
        unknown = [qid for qid in actual_ids if qid not in expected_ids]
        if missing:
            errors.append(f"缺少题号：{missing[:10]}")
        if unknown:
            errors.append(f"未知题号：{unknown[:10]}")
        if not missing and not unknown:
            errors.append("题号顺序与题目.json/答案模板不一致")

    convertible = 0
    fixed = 0
    for index, item in enumerate(answers, 1):
        qid = f"第 {index} 项"
        if not isinstance(item, dict):
            errors.append(f"{qid} 必须是对象")
            continue
        qid = item.get("题号", qid)
        if set(item) != {"题号", "查询语句"}:
            errors.append(f"{qid} 字段应恰好为 题号/查询语句，实际 {sorted(item)}")
            continue
        query = item["查询语句"]
        if not isinstance(query, str) or not query.strip():
            errors.append(f"{qid} 查询语句不能为空")
            continue
        if query != query.strip():
            errors.append(f"{qid} 查询语句首尾不应包含空白")
        if query == NONCONVERTIBLE:
            fixed += 1
            continue
        convertible += 1
        if "\n" in query or "\r" in query:
            errors.append(f"{qid} 查询语句包含换行符")
        try:
            validate_query(query)
        except ValidationError as exc:
            errors.append(f"{qid} 语法校验失败：{exc}")

    print(f"答案文件：{answer_path}")
    print(f"选手名称：{document.get('选手名称')!r}，参赛包编号：{document.get('参赛包编号')!r}")
    print(f"题目总数：{len(answers)}，可转换：{convertible}，不可转换：{fixed}")
    if errors:
        print(f"校验失败（{len(errors)} 项）：")
        for error in errors:
            print("  -", error)
        return errors
    print("校验通过：JSON 结构、题号完整性/顺序、非空查询、静态 FOFA 字段与语法均正常。")
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answer", nargs="?", default=str(ROOT / "答案.json"))
    parser.add_argument("--questions", default=str(ROOT / "data" / "questions.json"))
    parser.add_argument("--template", default=str(ROOT / "data" / "answer_template.json"))
    args = parser.parse_args(argv)
    try:
        errors = validate(Path(args.answer), Path(args.questions), Path(args.template))
    except Exception as exc:  # noqa: BLE001
        print(f"读取或解析失败：{exc}", file=sys.stderr)
        return 1
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
