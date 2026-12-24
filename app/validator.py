"""Lightweight static validation for FOFA query strings.

This is not a replacement for the FOFA search engine. It tokenises a query,
checks boolean-expression shape, balanced parentheses/quotes, known field
names, and obvious domain-level mistakes (ports outside 0-65535, malformed
IPv4/CIDR values).
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass

from .knowledge import NONCONVERTIBLE, fofa_fields

OPERATORS = ("==", "!=", "*=", ">=", "<=", "=", ">", "<")
BOOL_FIELDS = {
    "is_domain",
    "is_ipv6",
    "is_cloud",
    "is_fraud",
    "is_honeypot",
    "cert.is_equal",
    "cert.is_valid",
    "cert.is_match",
    "cert.is_expired",
}


class ValidationError(ValueError):
    """Raised when a query fails static validation."""


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    position: int


def tokenize(query: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    length = len(query)
    while i < length:
        ch = query[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "(":
            tokens.append(Token("LPAREN", ch, i))
            i += 1
            continue
        if ch == ")":
            tokens.append(Token("RPAREN", ch, i))
            i += 1
            continue
        if query.startswith("&&", i):
            tokens.append(Token("AND", "&&", i))
            i += 2
            continue
        if query.startswith("||", i):
            tokens.append(Token("OR", "||", i))
            i += 2
            continue
        if ch == '"':
            start = i
            i += 1
            out: list[str] = []
            closed = False
            while i < length:
                current = query[i]
                if current == "\\":
                    if i + 1 >= length:
                        raise ValidationError(f"字符串转义不完整（位置 {start}）")
                    nxt = query[i + 1]
                    if nxt in ('"', "\\"):
                        out.append(nxt)
                    else:
                        # Preserve unknown escapes literally rather than guessing.
                        out.append("\\" + nxt)
                    i += 2
                    continue
                if current == '"':
                    closed = True
                    i += 1
                    break
                out.append(current)
                i += 1
            if not closed:
                raise ValidationError(f"字符串引号未闭合（位置 {start}）")
            tokens.append(Token("STRING", "".join(out), start))
            continue
        matched_op = None
        for op in OPERATORS:
            if query.startswith(op, i):
                matched_op = op
                break
        if matched_op:
            tokens.append(Token("OP", matched_op, i))
            i += len(matched_op)
            continue
        ident = re.match(r"[A-Za-z_][A-Za-z0-9_.]*", query[i:])
        if ident:
            value = ident.group(0)
            if value in ("true", "false"):
                tokens.append(Token("BOOL", value, i))
            else:
                tokens.append(Token("FIELD", value, i))
            i += len(value)
            continue
        raise ValidationError(f"无法识别的字符 {ch!r}（位置 {i}）")
    return tokens


class _Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.index = 0
        self.fields: list[str] = []
        self.max_depth = 0

    def peek(self) -> Token | None:
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def take(self, kind: str | None = None) -> Token:
        token = self.peek()
        if token is None:
            raise ValidationError("查询语句意外结束")
        if kind is not None and token.kind != kind:
            raise ValidationError(
                f"位置 {token.position} 处期望 {kind}，实际为 {token.kind}"
            )
        self.index += 1
        return token

    def parse(self) -> list[str]:
        if not self.tokens:
            raise ValidationError("查询语句为空")
        self.parse_or(depth=0)
        if self.peek() is not None:
            token = self.peek()
            raise ValidationError(f"位置 {token.position} 处存在多余内容")
        return self.fields

    def parse_or(self, depth: int) -> None:
        self.parse_and(depth + 1)
        while self.peek() is not None and self.peek().kind == "OR":
            self.take("OR")
            self.parse_and(depth + 1)

    def parse_and(self, depth: int) -> None:
        self.parse_factor(depth + 1)
        while self.peek() is not None and self.peek().kind == "AND":
            self.take("AND")
            self.parse_factor(depth + 1)

    def parse_factor(self, depth: int) -> None:
        self.max_depth = max(self.max_depth, depth)
        token = self.peek()
        if token is None:
            raise ValidationError("查询语句在表达式处意外结束")
        if token.kind == "LPAREN":
            self.take("LPAREN")
            self.parse_or(depth + 1)
            closing = self.take("RPAREN")
            if self.peek() is None and closing is None:
                raise ValidationError("括号未闭合")
            return
        field_token = self.take("FIELD")
        field = field_token.value
        op_token = self.take("OP")
        value_token = self.peek()
        if value_token is None:
            raise ValidationError(f"字段 {field} 缺少比较值")
        if value_token.kind not in ("STRING", "BOOL"):
            raise ValidationError(
                f"字段 {field} 的值必须是双引号字符串或布尔值（位置 {value_token.position}）"
            )
        self.take()
        value = value_token.value

        known = fofa_fields()
        if field not in known:
            raise ValidationError(f"未知查询字段：{field}（位置 {field_token.position}）")
        if field in BOOL_FIELDS:
            if value_token.kind != "BOOL" or op_token.value not in ("=", "==") or value not in ("true", "false"):
                raise ValidationError(
                    f"布尔字段 {field} 只接受不带引号的 =true / =false 形式（位置 {field_token.position}）"
                )
        if field == "port" and op_token.value in ("=", "==", "!="):
            if not value.isdigit():
                raise ValidationError(f"端口值不是整数：{value!r}")
            port = int(value)
            if port < 0 or port > 65535:
                raise ValidationError(f"端口超出合法范围 0-65535：{port}")
        if field == "ip" and op_token.value in ("=", "==", "!="):
            _validate_ip_value(value)
        self.fields.append(field)


def _validate_ip_value(value: str) -> None:
    text = value.strip()
    if not text:
        raise ValidationError("IP 值不能为空")
    # FOFA accepts single addresses and CIDR networks. Ranges are not assumed.
    try:
        ipaddress.ip_network(text, strict=False)
    except ValueError as exc:
        raise ValidationError(f"IP 地址或网段格式非法：{text!r}") from exc


def parse_query(query: str) -> list[str]:
    """Parse a query and return the list of referenced fields."""
    tokens = tokenize(query)
    parser = _Parser(tokens)
    return parser.parse()


def validate_query(query: str) -> list[str]:
    """Validate a query, returning referenced fields or raising ValidationError."""
    if not isinstance(query, str) or not query.strip():
        raise ValidationError("查询语句不能为空")
    if query.strip() == NONCONVERTIBLE:
        return []
    if "\n" in query or "\r" in query:
        raise ValidationError("查询语句不应包含换行")
    return parse_query(query)


def extract_fields(query: str) -> list[str]:
    """Return referenced fields in first-seen order, tolerating invalid input."""
    try:
        seen: list[str] = []
        for field in parse_query(query):
            if field not in seen:
                seen.append(field)
        return seen
    except ValidationError:
        found = re.findall(r"(?<![A-Za-z0-9_.])([a-z][a-z0-9_.]*)\s*(?:==|!=|\*=|>=|<=|=|>|<)", query)
        out: list[str] = []
        for field in found:
            if field not in out:
                out.append(field)
        return out
