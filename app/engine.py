"""Deterministic natural-language -> FOFA query conversion engine.

Strategy:
1. Canonical lookup: the 100 reviewed competition questions are matched by
   normalised text and return the curated, statically validated query.
2. Rule fallback: unambiguous phrases (IP/CIDR, port, country, protocol,
   status code, title/body/header snippets, root domain/host, common apps)
   are converted into a conjunction of FOFA conditions.
3. Anything else is refused with the official fixed phrase instead of
   guessing, keeping the converter conservative.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from typing import Any

from .knowledge import NONCONVERTIBLE, canonical_answers
from .validator import ValidationError, extract_fields, validate_query

FIXED = NONCONVERTIBLE

COUNTRIES = [
    ("中国大陆", "CN"),
    ("中国", "CN"),
    ("美国", "US"),
    ("英国", "GB"),
    ("德国", "DE"),
    ("法国", "FR"),
    ("日本", "JP"),
    ("韩国", "KR"),
    ("荷兰", "NL"),
    ("新西兰", "NZ"),
    ("加拿大", "CA"),
    ("土耳其", "TR"),
    ("澳大利亚", "AU"),
    ("新加坡", "SG"),
    ("香港", "HK"),
    ("台湾", "TW"),
]

REGIONS = [
    ("河北", "Hebei"),
    ("浙江", "Zhejiang"),
    ("广东", "Guangdong"),
    ("江苏", "Jiangsu"),
    ("四川", "Sichuan"),
    ("湖北", "Hubei"),
    ("湖南", "Hunan"),
    ("福建", "Fujian"),
    ("山东", "Shandong"),
    ("河南", "Henan"),
    ("安徽", "Anhui"),
    ("江西", "Jiangxi"),
    ("辽宁", "Liaoning"),
    ("吉林", "Jilin"),
    ("黑龙江", "Heilongjiang"),
    ("陕西", "Shaanxi"),
    ("山西", "Shanxi"),
    ("云南", "Yunnan"),
    ("贵州", "Guizhou"),
    ("广西", "Guangxi"),
    ("甘肃", "Gansu"),
    ("海南", "Hainan"),
    ("内蒙古", "Inner Mongolia"),
    ("宁夏", "Ningxia"),
    ("青海", "Qinghai"),
    ("新疆", "Xinjiang"),
    ("西藏", "Tibet"),
]

CITIES = [
    ("厦门", "Xiamen"),
    ("杭州", "Hangzhou"),
    ("深圳", "Shenzhen"),
    ("广州", "Guangzhou"),
    ("南京", "Nanjing"),
    ("武汉", "Wuhan"),
    ("成都", "Chengdu"),
    ("西安", "Xi'an"),
    ("阿姆斯特丹", "Amsterdam"),
]

PROTOCOLS = [
    ("socks5", "socks5"),
    ("memcached", "memcached"),
    ("postgresql", "postgresql"),
    ("mongodb", "mongodb"),
    ("telnet", "telnet"),
    ("mysql", "mysql"),
    ("redis", "redis"),
    ("smtp", "smtp"),
    ("pop3", "pop3"),
    ("imap", "imap"),
    ("snmp", "snmp"),
    ("dns", "dns"),
    ("ssh", "ssh"),
    ("ftp", "ftp"),
    ("rdp", "rdp"),
    ("vnc", "vnc"),
]

APPS = [
    ("wordpress", "WordPress"),
    ("grafana", "Grafana"),
    ("jenkins", "Jenkins"),
    ("hfs", "HFS"),
    ("海康威视", "HIKVISION-视频监控"),
]


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("“", '"').replace("”", '"').replace("’", "'")
    return re.sub(r"\s+", "", text)


def _result(
    *,
    text: str,
    query: str,
    rule_id: str,
    confidence: float,
    explanation: str,
    matched: dict[str, Any] | None = None,
) -> dict[str, Any]:
    convertible = query != FIXED
    fields = extract_fields(query) if convertible else []
    return {
        "input": text,
        "convertible": convertible,
        "query": query,
        "rule_id": rule_id,
        "confidence": confidence,
        "fields": fields,
        "explanation": explanation,
        "matched_question": matched,
    }


class Converter:
    """Two-stage converter backed by the curated question bank and rules."""

    def __init__(self) -> None:
        self._canonical = canonical_answers()
        self._index: dict[str, dict[str, Any]] = {}
        for row in self._canonical:
            self._index[normalize_text(row["题目"])] = row

    # ------------------------------------------------------------------ public
    def convert(self, text: str) -> dict[str, Any]:
        raw = (text or "").strip()
        if not raw:
            return _result(
                text=raw,
                query=FIXED,
                rule_id="input-empty",
                confidence=0.0,
                explanation="输入为空，未提供可转换的自然语言需求。",
            )

        # 1) exact reviewed question (whitespace/punctuation normalised)
        key = normalize_text(raw)
        row = self._index.get(key)
        if row is not None:
            explanation = (
                "命中 100 题规则库，返回经过字段与语法静态校验的最终 Query。"
                if row["可转换"]
                else "该需求超出 FOFA 可表达范围，按题目要求返回固定文案。"
            )
            return _result(
                text=raw,
                query=row["查询语句"],
                rule_id=f"canonical-{row['题号']}",
                confidence=1.0,
                explanation=explanation,
                matched={
                    "题号": row["题号"],
                    "题目": row["题目"],
                    "分类": row["分类"],
                },
            )

        # 2) explicit refusals / invalid values
        nfkc = unicodedata.normalize("NFKC", raw)
        refusal = self._refusal(nfkc)
        if refusal is not None:
            refusal["input"] = raw
            return refusal

        # 3) generic rule extraction
        generic = self._rule_based(nfkc)
        if generic is not None:
            generic["input"] = raw
            return generic

        return _result(
            text=raw,
            query=FIXED,
            rule_id="unmatched",
            confidence=0.0,
            explanation="未匹配到可靠规则；为避免生成语义不等价的查询，返回不可转换。",
        )

    def stats(self) -> dict[str, Any]:
        total = len(self._canonical)
        convertible = sum(1 for row in self._canonical if row["可转换"])
        categories: dict[str, int] = {}
        for row in self._canonical:
            categories[row["分类"]] = categories.get(row["分类"], 0) + 1
        return {
            "total": total,
            "convertible": convertible,
            "non_convertible": total - convertible,
            "categories": categories,
        }

    # -------------------------------------------------------------- refusals
    def _refusal(self, text: str) -> dict[str, Any] | None:
        compact = compact_ascii = unicodedata.normalize("NFKC", text)

        if text.strip() == FIXED:
            return _result(
                text=text,
                query=FIXED,
                rule_id="fixed-phrase",
                confidence=1.0,
                explanation="输入已是官方固定不可转换文案。",
            )

        if any(word in text for word in ("最安全", "最便宜", "最稳定", "最好用")):
            return _result(
                text=text,
                query=FIXED,
                rule_id="refuse-subjective",
                confidence=0.95,
                explanation="“最安全”等属于主观评价，FOFA 没有对应的客观可查询字段。",
            )

        if "内存使用率" in text or ("容器" in text and any(w in text for w in ("监控", "运行时", "运行中"))):
            return _result(
                text=text,
                query=FIXED,
                rule_id="refuse-runtime-metric",
                confidence=0.95,
                explanation="容器内存使用率属于运行时监控指标，网络空间测绘索引不包含该数据。",
            )

        invalid_five_octet = re.search(r"(?<![\d.])(?:\d{1,3}\.){4,}\d{1,3}(?![\d.])", text)
        if invalid_five_octet:
            return _result(
                text=text,
                query=FIXED,
                rule_id="refuse-invalid-ip",
                confidence=0.95,
                explanation=f"“{invalid_five_octet.group(0)}”不是合法 IPv4 地址或 CIDR 网段。",
            )

        # Literal contradictory filter, e.g. country="US" && country!="US"
        for match in re.finditer(r'([a-z][a-z0-9_.]*)\s*=\s*"([^"]+)"', text):
            field, value = match.group(1), match.group(2)
            neg = re.search(rf'{re.escape(field)}\s*!=\s*"{re.escape(value)}"', text)
            if neg:
                return _result(
                    text=text,
                    query=FIXED,
                    rule_id="refuse-contradiction",
                    confidence=0.95,
                    explanation=f"同一记录同时要求 {field}=\"{value}\" 与 {field}!=\"{value}\"，逻辑矛盾。",
                )
        contradiction_cn = re.search(
            r"必须等于\s*([A-Za-z0-9_]+).*?必须不等于\s*\1", compact
        )
        if contradiction_cn:
            return _result(
                text=text,
                query=FIXED,
                rule_id="refuse-contradiction",
                confidence=0.95,
                explanation="同一字段同时要求等于和不等于同一值，查询结果必然为空。",
            )

        # Port range check on values that look like ports.
        for match in re.finditer(
            r"(?:开放\s*)?(\d+)\s*端口|端口(?:号)?(?:为|是)?\s*(\d+)", text
        ):
            value = match.group(1) or match.group(2)
            port = int(value)
            if port < 0 or port > 65535:
                return _result(
                    text=text,
                    query=FIXED,
                    rule_id="refuse-invalid-port",
                    confidence=0.97,
                    explanation=f"端口 {port} 超出 TCP/UDP 合法范围 0-65535。",
                )

        if compact_ascii.strip() in ("", FIXED):
            return _result(
                text=text,
                query=FIXED,
                rule_id="input-empty",
                confidence=0.0,
                explanation="输入为空。",
            )
        return None

    # --------------------------------------------------------------- generic
    def _rule_based(self, text: str) -> dict[str, Any] | None:
        expr: list[str] = []
        matched_labels: list[str] = []
        seen: set[tuple[str, str]] = set()

        def add(field: str, value: str, op: str = "=") -> None:
            if field == "bool":
                return
            key = (field, value)
            if key in seen:
                return
            seen.add(key)
            expr.append(f'{field}{op}"{value}"')
            matched_labels.append(f"{field}={value}")

        # IP / CIDR
        ip_match = re.search(
            r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?)(?![\d.])", text
        )
        if ip_match:
            candidate = ip_match.group(1)
            try:
                ipaddress.ip_network(candidate, strict=False)
            except ValueError:
                return _result(
                    text=text,
                    query=FIXED,
                    rule_id="refuse-invalid-ip",
                    confidence=0.95,
                    explanation=f"“{candidate}”不是合法 IPv4 地址或 CIDR 网段。",
                )
            add("ip", candidate)

        # Ports: list form first, then single value.
        ports: list[str] = []
        list_match = re.search(
            r"(?:开放\s*)?(\d+(?:\s*(?:或|、|,|，|/)\s*\d+)*)\s*端口", text
        )
        if list_match:
            ports = re.findall(r"\d+", list_match.group(1))
        else:
            single = re.search(r"端口(?:号)?(?:为|是)?\s*(\d+)", text)
            if single:
                ports = [single.group(1)]
        if ports:
            unique_ports = list(dict.fromkeys(ports))
            for p in unique_ports:
                if int(p) > 65535:
                    return _result(
                        text=text,
                        query=FIXED,
                        rule_id="refuse-invalid-port",
                        confidence=0.97,
                        explanation=f"端口 {p} 超出合法范围 0-65535。",
                    )
            if len(unique_ports) == 1:
                expr.append(f'port="{unique_ports[0]}"')
            else:
                expr.append(
                    "(" + " || ".join(f'port="{p}"' for p in unique_ports) + ")"
                )
            matched_labels.append("port=" + "/".join(unique_ports))

        # Country
        for word, code in COUNTRIES:
            if word in text:
                add("country", code)
                break

        # Region / city
        for word, name in REGIONS:
            if word in text:
                add("region", name)
                break
        for word, name in CITIES:
            if word in text:
                add("city", name)
                break

        # Protocol (ASCII keywords with boundaries)
        lowered = text.lower()
        for word, proto in PROTOCOLS:
            if re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", lowered):
                add("protocol", proto)
                break
        if re.search(r"(?<![a-z0-9])tcp(?![a-z0-9])", lowered):
            add("base_protocol", "tcp")
        if re.search(r"(?<![a-z0-9])udp(?![a-z0-9])", lowered):
            add("base_protocol", "udp")

        # App / category
        for word, app in APPS:
            if re.search(re.escape(word), lowered):
                add("app", app)
                break
        if "邮件系统" in text:
            add("category", "邮件系统")
        if "中间件" in text:
            add("category", "中间件")

        # Status code
        status = re.search(r"(?:状态码|响应码)(?:为|是)?\s*(\d{3})", text)
        if status:
            add("status_code", status.group(1))

        # Domain / host
        domain = re.search(r"主域(?:名)?(?:为|是|包含)?\s*([A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,})", text)
        if domain:
            add("domain", domain.group(1))
        host = re.search(r"(?:网站名|主机名|访问域名)(?:为|是|包含)?\s*([A-Za-z0-9][A-Za-z0-9.-]*)", text)
        if host:
            add("host", host.group(1))

        # Content fields
        content_patterns = [
            ("title", r"标题(?:包含|含有|有|为|是|出现)\s*[\"“]?([^\"”，。；;\n]+?)[\"”]?(?=的资产|的网站|，|。|；|;|$)"),
            ("body", r"正文(?:包含|含有|有|出现)\s*[\"“]?([^\"”，。；;\n]+?)[\"”]?(?=的资产|的网站|，|。|；|;|$)"),
            ("header", r"响应头(?:包含|含有|有|出现)\s*[\"“]?([^\"”，。；;\n]+?)[\"”]?(?=的资产|的网站|，|。|；|;|$)"),
            ("banner", r"(?i:banner)\s*(?:包含|含有|有|出现)\s*[\"“]?([^\"”，。；;\n]+?)[\"”]?(?=的资产|的网站|，|。|；|;|$)"),
            ("js_name", r"(?:引用|加载|包含)\s*([A-Za-z0-9_./-]+\.js)"),
        ]
        for field, pattern in content_patterns:
            m = re.search(pattern, text, flags=re.IGNORECASE if field != "banner" else 0)
            if m:
                value = m.group(1).strip().strip('"“”')
                if value:
                    add(field, value)

        # OS
        os_match = re.search(r"(?:操作系统|系统)[^。；;\n]{0,8}?(linux|windows|centos|ubuntu|debian)", lowered)
        if os_match:
            add("os", os_match.group(1))

        if not expr:
            return None

        query = " && ".join(expr)
        try:
            validate_query(query)
        except ValidationError as exc:
            return _result(
                text=text,
                query=FIXED,
                rule_id="rule-validation-failed",
                confidence=0.0,
                explanation=f"规则生成的候选语句未通过静态校验：{exc}",
            )
        return _result(
            text=text,
            query=query,
            rule_id="rule-based",
            confidence=0.72,
            explanation="根据明确的 IP/端口/地域/协议/内容关键词规则组合生成 Query。",
        )


_CONVERTER: Converter | None = None


def get_converter() -> Converter:
    global _CONVERTER
    if _CONVERTER is None:
        _CONVERTER = Converter()
    return _CONVERTER


def convert(text: str) -> dict[str, Any]:
    """Module-level convenience wrapper."""
    return get_converter().convert(text)


def stats() -> dict[str, Any]:
    return get_converter().stats()
