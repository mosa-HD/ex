# FOFA Query Assistant

将自然语言资产搜索需求转换为合法、可执行的 **FOFA 查询语句**，并附带参赛包 `pkg-08e82c8d` 的 100 题审校答案与完整交付物。

- 选手名称：`huang`
- 参赛包编号：`pkg-08e82c8d`
- 最终答案文件：根目录 [`答案.json`](答案.json)（100 题，95 条可转换 Query + 5 条官方固定不可转换文案）
- 技术栈：Python 3.12 标准库（零第三方依赖）、原生 HTML/CSS/JS、Docker / Docker Compose、`unittest`

## 功能特性

1. **实时转换器**：输入自然语言需求，返回单条 FOFA Query、是否可转换、引用字段、规则编号、置信度与说明。
2. **100 题答案库**：逐题浏览、关键词搜索、按可转换性/分类筛选、一键复制单条 Query。
3. **答案文件导出**：API 与页面均可下载符合官方模板的 `答案.json`。
4. **静态语法校验**：对全部 Query 做词法/语法解析，检查括号与引号平衡、字段白名单、布尔字段写法、端口范围（0–65535）、IPv4/CIDR 合法性。
5. **保守拒绝策略**：主观评价、运行时监控指标、非法端口、非法 IP、同字段矛盾条件统一返回 `该需求不能直接转换为FOFA搜索语句`，不向查询中混入解释或 Markdown。
6. **可复现构建**：`scripts/build_answers.py` 生成答案，`scripts/validate_answer.py` 校验格式与语法，单元测试覆盖转换引擎、校验器、答案文件和 HTTP API。

## 快速开始

### Docker Compose（推荐）

```bash
docker compose up --build -d
# 打开 http://localhost:8000
docker compose ps
curl http://localhost:8000/api/health
docker compose down
```

### 直接使用 Docker

```bash
docker build -t fofa-query-assistant:1.0.0 .
docker run --rm -p 8000:8000 --name fofa-query-assistant fofa-query-assistant:1.0.0
```

### 本机 Python 运行（Python 3.11+，无第三方依赖）

```bash
python -m app
# 或指定地址端口
python -m app --host 127.0.0.1 --port 8000
```

打开 <http://localhost:8000> 即可使用 Web 界面。

### 生成与校验答案

```bash
python scripts/build_answers.py
python scripts/validate_answer.py
python -m unittest discover -s tests -v
```

`build_answers.py` 支持 `--participant` 与 `--output` 参数；默认生成项目根目录的 `答案.json`。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/` | Web 界面 |
| `GET` | `/api/health` | 健康检查与服务/参赛包信息 |
| `GET` | `/api/stats` | 题目总数、可转换/不可转换数量、分类统计 |
| `GET` | `/api/questions` | 题目与答案列表，支持 `q`、`convertible=true/false`、`category`、`limit`、`offset` |
| `GET` | `/api/questions/{题号}` | 单题详情（含引用字段） |
| `POST` | `/api/convert` | 请求体 `{"text": "自然语言需求"}`，返回转换结果 |
| `GET` | `/api/answers` | 官方模板形状的完整答案 JSON |
| `GET` | `/api/answers/download` | 以附件形式下载 `答案.json` |
| `GET` | `/api/fields` | 内置 FOFA 字段白名单与中文/英文说明 |

示例：

```bash
curl -s "http://localhost:8000/api/questions?q=%E6%B1%9F%E5%8E%9F%E9%81%93"
curl -s "http://localhost:8000/api/questions?convertible=false"
curl -s -X POST http://localhost:8000/api/convert \
  -H "Content-Type: application/json" \
  -d '{"text":"搜索开放 8080 端口的资产"}'
```

转换响应示例：

```json
{
  "input": "搜索开放 8080 端口的资产",
  "convertible": true,
  "query": "port=\"8080\"",
  "rule_id": "rule-based",
  "confidence": 0.72,
  "fields": ["port"],
  "explanation": "根据明确的 IP/端口/地域/协议/内容关键词规则组合生成 Query。",
  "matched_question": null
}
```

## 项目结构

```text
.
├─ app/
│  ├─ __init__.py          # 包版本
│  ├─ __main__.py          # python -m app 入口
│  ├─ knowledge.py         # 题库、答案规则库、字段表与答案文档构建
│  ├─ engine.py            # 规则库命中 + 确定性模式抽取 + 保守拒绝
│  ├─ validator.py         # FOFA Query 词法/语法静态校验
│  ├─ server.py            # 零依赖 ThreadingHTTPServer 与 REST API
│  └─ static/              # index.html / style.css / app.js / favicon.svg
├─ data/
│  ├─ questions.json       # 100 道题目（来自官方题目.json）
│  ├─ answer_template.json # 官方空白答案模板结构
│  ├─ canonical_answers.json # 100 条审校答案 + 分类元数据
│  ├─ fofa_fields.json     # 官方查询字段子集（用于白名单校验）
│  └─ package.json         # 参赛包编号、发放时间等元数据
├─ docs/
│  ├─ README.docx / 题目.docx / 答案模板.docx / 参赛包.docx
│  └─ REFERENCES.md        # 语法依据、公开来源与争议题处理
├─ scripts/
│  ├─ build_answers.py     # 生成 答案.json
│  └─ validate_answer.py   # 校验 JSON 结构、题号、静态语法
├─ tests/                  # 21 个单元/集成测试
├─ 答案.json               # 最终提交文件
├─ Dockerfile
├─ docker-compose.yml
├─ .dockerignore / .gitignore
└─ README.md
```

## 转换策略

转换器采用两阶段设计，优先保证准确率与可复现性：

1. **审校规则库命中**：对 100 道题目的自然语言文本做 Unicode NFKC 与空白归一化后精确匹配，直接返回逐题审校后的 Query 或固定不可转换文案（置信度 1.0）。
2. **确定性规则回退**：对规则库之外的需求，抽取明确的 IP/CIDR、端口、国家/地区/城市、协议/传输层、应用、状态码、主域/主机名、标题/正文/响应头/Banner 等条件并按 `&&` 组合；对含“或”的端口列表生成括号 OR 组。
3. **保守拒绝**：包含主观评价、运行时监控指标、非法端口（>65535）、五段式非法 IP、字面矛盾筛选或无法可靠映射的需求，一律返回固定不可转换文案，不猜测字段或值。

字段与语法约束遵循 FOFA 官方文档与公开前端字段表：`=` 包含、`==` 完全匹配、`!=` 排除、`*= ` 通配（`*` 任意长度、`?` 单字符）；`app` 不使用 `!=`；布尔字段使用不带引号 `true`/`false`；中国大陆通过 `country="CN"` 与 `region!="HK"`、`region!="MO"`、`region!="TW"` 限定；证书字段区分 `cert.is_equal` / `cert.is_match` / `cert.is_expired`；`cert.sn` 使用十进制。详见 [`docs/REFERENCES.md`](docs/REFERENCES.md)。

## 答案文件格式

```json
{
  "选手名称": "huang",
  "参赛包编号": "pkg-08e82c8d",
  "答案": [
    {"题号": "M001-S009", "查询语句": "ip=\"20.247.40.92\""}
  ]
}
```

- UTF-8（无 BOM），文件约 14 KB（远小于 8 MB）。
- 100 个题号与 `data/questions.json`、官方答案模板顺序完全一致；无缺题、重复或未知题号。
- 不可转换题仅出现在 `M091-S009`、`M092-S007`、`M093-S004`、`M094-S004`、`M095-S010`，逐字填写 `该需求不能直接转换为FOFA搜索语句`。
- 可转换题只填写单条最终 Query，不含解释、代码块或换行。

## 测试

```bash
python -m unittest discover -s tests -v
```

覆盖范围：

- `tests/test_engine.py`：100 题规则库逐条命中、固定文案、空白/全角归一化、规则回退与拒绝场景。
- `tests/test_validator.py`：95 条可转换 Query 全量解析、字段提取、转义字符串、非法端口/IP、括号与引号错误、布尔字段约束。
- `tests/test_answer_file.py`：最终 `答案.json` 的大小、编码、顶层字段、题号顺序、固定文案数量与代表性审校答案。
- `tests/test_server.py`：健康检查、统计、题目搜索/筛选、转换 POST、答案下载、静态页面与 404。

## 验证边界

当前环境没有可用的 FOFA 登录账号或 API Key，**未对 100 条 Query 执行线上检索或取得比赛评分**。全部答案依据官方字段语法、公开文档与同题语义审校完成，并通过本地静态语法校验；正式成绩以比赛网站统一执行环境为准。`scripts/validate_answer.py` 与单元测试用于防止格式、题号与语法层面的低级错误，不宣称等价于 FOFA 引擎实测。
