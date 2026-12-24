"""Zero-dependency HTTP server for FOFA Query Assistant."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__
from .engine import get_converter
from .knowledge import (
    NONCONVERTIBLE,
    answer_document,
    fofa_fields,
    package_info,
    question_rows,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY = 64 * 1024


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = f"FofaQueryAssistant/{__version__}"

    # ------------------------------------------------------------ utilities
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, payload: Any, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8", headers)

    def _error(self, status: int, message: str) -> None:
        self._json({"error": message, "status": status}, status=status)

    def _parse_url(self) -> tuple[str, dict[str, list[str]]]:
        parsed = urllib.parse.urlsplit(self.path)
        return parsed.path, urllib.parse.parse_qs(parsed.query)

    # ----------------------------------------------------------------- routes
    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send(HTTPStatus.NO_CONTENT, b"", "text/plain; charset=utf-8")

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        path, params = self._parse_url()
        try:
            if path in ("/", "/index.html"):
                return self._serve_static("index.html")
            if path.startswith("/static/"):
                return self._serve_static(path[len("/static/") :])
            if path == "/favicon.ico":
                return self._serve_static("favicon.svg")
            if path == "/api/health":
                return self._json(
                    {
                        "status": "ok",
                        "service": "fofa-query-assistant",
                        "version": __version__,
                        "package": package_info(),
                    }
                )
            if path == "/api/stats":
                return self._json({"stats": get_converter().stats(), **package_info()})
            if path == "/api/questions":
                return self._questions(params)
            if path.startswith("/api/questions/"):
                qid = urllib.parse.unquote(path[len("/api/questions/") :])
                return self._question_detail(qid)
            if path == "/api/answers":
                return self._json(answer_document())
            if path == "/api/answers/download":
                body = _json_bytes(answer_document()) + b"\n"
                return self._send(
                    200,
                    body,
                    "application/json; charset=utf-8",
                    {
                        "Content-Disposition": "attachment; filename=\"answers.json\"; filename*=UTF-8''%E7%AD%94%E6%A1%88.json"
                    },
                )
            if path == "/api/fields":
                fields = [
                    {"field": name, "description": meta.get("description", "")}
                    for name, meta in sorted(fofa_fields().items())
                ]
                return self._json({"total": len(fields), "fields": fields})
            if path.startswith("/api/"):
                return self._error(404, "接口不存在")
            return self._error(404, "页面不存在")
        except BrokenPipeError:
            return
        except Exception as exc:  # defensive: keep API JSON-shaped
            self._error(500, f"服务器内部错误：{exc}")

    def do_POST(self) -> None:  # noqa: N802
        path, _ = self._parse_url()
        if path != "/api/convert":
            return self._error(404, "接口不存在")
        content_length = int(self.headers.get("Content-Length") or 0)
        if content_length > MAX_BODY:
            return self._error(413, "请求体过大")
        try:
            raw = self.rfile.read(content_length) if content_length else b""
            payload = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(400, "请求体必须是 UTF-8 JSON")
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            return self._error(400, "请求体需要包含字符串字段 text")
        text = payload["text"].strip()
        if not text:
            return self._error(400, "text 不能为空")
        if len(text) > 4000:
            return self._error(400, "text 过长（最多 4000 字符）")
        result = get_converter().convert(text)
        self._json(result)

    # ------------------------------------------------------------- handlers
    def _serve_static(self, relative: str) -> None:
        relative = urllib.parse.unquote(relative)
        target = (STATIC_DIR / relative).resolve()
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            return self._error(403, "禁止访问")
        if not target.is_file():
            return self._error(404, "静态资源不存在")
        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            mime = "application/javascript; charset=utf-8"
        if target.suffix in (".html", ".css"):
            mime = f"{mime or 'text/plain'}; charset=utf-8"
        if target.suffix == ".svg":
            mime = "image/svg+xml"
        self._send(200, target.read_bytes(), mime or "application/octet-stream")

    def _questions(self, params: dict[str, list[str]]) -> None:
        rows = question_rows()
        q = (params.get("q", [""])[0] or "").strip().lower()
        convertible = (params.get("convertible", [""])[0] or "").strip().lower()
        category = (params.get("category", [""])[0] or "").strip()
        if q:
            rows = [
                row
                for row in rows
                if q in row["题号"].lower()
                or q in row["题目"].lower()
                or q in row["查询语句"].lower()
            ]
        if convertible in ("true", "false"):
            flag = convertible == "true"
            rows = [row for row in rows if bool(row["可转换"]) is flag]
        if category:
            rows = [row for row in rows if row["分类"] == category]

        total = len(rows)
        try:
            limit = max(1, min(200, int(params.get("limit", ["100"])[0])))
            offset = max(0, int(params.get("offset", ["0"])[0]))
        except ValueError:
            return self._error(400, "limit/offset 必须为整数")
        page = rows[offset : offset + limit]
        for row in page:
            row["字段"] = extract(row["查询语句"])
        self._json(
            {
                "total": total,
                "offset": offset,
                "limit": limit,
                "items": page,
                "fixed_nonconvertible": NONCONVERTIBLE,
            }
        )

    def _question_detail(self, qid: str) -> None:
        for row in question_rows():
            if row["题号"].lower() == qid.lower():
                row = dict(row)
                row["字段"] = extract(row["查询语句"])
                return self._json(row)
        return self._error(404, f"未找到题号 {qid}")


def extract(query: str) -> list[str]:
    from .validator import extract_fields

    return extract_fields(query)


def run(host: str = "0.0.0.0", port: int = 8000) -> None:
    get_converter()  # warm caches before accepting requests
    httpd = ThreadingHTTPServer((host, port), Handler)
    sys.stderr.write(
        f"FOFA Query Assistant {__version__} listening on http://{host}:{port}\n"
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        sys.stderr.write("\nShutting down...\n")
    finally:
        httpd.server_close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="FOFA Query Assistant server")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args(argv)
    run(args.host, args.port)


if __name__ == "__main__":
    main()
