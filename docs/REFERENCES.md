# 参考资料与依据

本项目不包含 FOFA 账号、API Key 或任何密钥；100 条 Query 均来自公开语法资料、官方文档与题目语义的静态审校。
评分以比赛网站的统一执行环境为准，静态校验不等同于线上实测结果。

## FOFA 官方资料

- FOFA 帮助中心 / 查询语法：<https://fofa.info/help_articles/list>
- FOFA API 文档与返回/查询字段：<https://fofa.info/api>
- FOFA 官方 Go SDK（含 favicon 图标哈希算法 `iconhash.go`）：<https://github.com/FofaInfo/GoFOFA>
- FOFA 前端查询字段元数据（`https://fofa.info` 公开静态资源）：用于核对字段名、`=` / `==` / `!=` / `*=` 与布尔字段写法。

关键语法结论：

- `=` 为包含匹配，`==` 为完全匹配，`!=` 为排除，`*=` 支持 `*`（任意长度）与 `?`（单个字符）。
- `field==""` 与 `field!=""` 用于存在性/非空判断；`is_domain`、`is_ipv6`、`is_cloud`、`cert.is_equal`、`cert.is_valid`、`cert.is_match`、`cert.is_expired` 等布尔字段使用不带引号的 `=true` / `=false`。
- `app` 字段不支持 `!=`，需要排除应用/产品时使用支持否定的字段（如 `product!="..."`）。
- `type="subdomain"` 表示网站类资产，`type="service"` 表示协议资产。
- 中国大陆范围按官方示例排除港澳台：`country="CN" && region!="HK" && region!="MO" && region!="TW"`。
- 证书字段：`cert.is_equal` 表示颁发者与持有者关系；`cert.is_match` 表示证书与域名匹配关系；`cert.is_expired=false` 表示未过期；`cert.sn` 使用十进制序列号；`cert.subject.cn` / `cert.issuer.org` / `cert.issuer.cn` / `cert.domain` 分别对应持有者 CN、颁发者组织、颁发者 CN、证书根域。

## 题目相关公开资料

- Jenkins 官方安全文档（M096 的 TCP Agent Listener Port 诊断字段）：<https://www.jenkins.io/doc/book/security/services/>
- octodex 页面与 favicon（M097）：<https://octodex.github.com/>、<https://octodex.github.com/favicon.ico>
- FOFA 官方安全通报（海康威视 `app="HIKVISION-视频监控"`、Apache `app="APACHE-Web-Server"` 等公开示例）：
  - <https://nosec.org/home/detail/4869.html>
  - <https://nosec.org/home/detail/4881.html>
- Apache HTTP Server 2.4 漏洞公告（M099 产品归属）：<https://httpd.apache.org/security/vulnerabilities_24.html>
- ProjectDiscovery 官方模板查询元数据（Grafana / WordPress 等产品标签交叉核对）：<https://github.com/projectdiscovery/nuclei-templates>
- AVL Code 仿冒公安部域名案例（M098 子域嫁接特征）：<https://www.avlcode.cn/cases/fake-mps-domain/>

## 争议题处理说明

| 题号 | 处理 |
|---|---|
| M005-S004 | `host="vpn" && type="subdomain" && is_domain=true`：以“网站的访问域名包含 vpn”为主，并限定网站类与已绑定域名资产。 |
| M007-S007 / M008-S009 | 使用 FOFA 英文地名 `Gangwon-do`、`Bavaria`、`Munich`。 |
| M010-S009 | 题面列出三类亚马逊服务，对应 `Amazon-EC2`、`Amazon-S3`、`Amazon-Elastic-Beanstalk` 三个 `cloud_name` 的 OR 组。 |
| M011-S005 | 华为云标签使用 `cloud_name="HuaWeiCloud"`。 |
| M023-S002 | 枚举 `host` 的裸值、带端口、`http://`、`https://` 形态，并用 `?.?.163.com` 表达恰好两级单字符子域。 |
| M042-S003 | “证书持有者名称包含 example.com 特征”用 `cert.subject.cn="example.com"`，“证书包含域名”用 `cert="example.com"`。 |
| M046-S013 / M055-S003 / M067-S008 / M071-S006 | 中国大陆统一排除 `region!="HK"`、`region!="MO"`、`region!="TW"`。 |
| M070-S003 | 排除亚马逊云使用 `cloud_name!="Amazon"`，以包含式不等覆盖 Amazon 前缀标签。 |
| M072-S008 | 因 `app` 不支持 `!=`，使用 `product!="NGINX" && product!="WAF"`。 |
| M090-S008 | 保留 `Etag` 与 `Content-Length` 的具体值，其余响应头以 `字段名:` 形式要求存在。 |
| M097-S001 | 按 GoFOFA 图标哈希算法复算 favicon 得 `icon_hash="-1493334710"`，并排除原站点 `host!="octodex.github.com"`。 |
| M098-S001 | 以“子域嫁接 gov.cn 到非 gov.cn 根域”为仿冒特征：`host=".gov.cn." && domain!="gov.cn"`。 |
| M099-S001 | 按 FOFA 官方公开通报使用产品指纹 `app="APACHE-Web-Server"`。 |
| M100-S001 | 十六进制序列号转十进制：`0x63BD83716214836EF80075356161EB06` → `132577581667764526475870473477991557894`。 |

## 不可转换题目

| 题号 | 原因 |
|---|---|
| M091-S009 | 端口 1000000 超出 0–65535。 |
| M092-S007 | `1.2.3.4.5` 不是合法 IPv4 地址或网段。 |
| M093-S004 | 同一记录同时要求 `country` 等于且不等于 `US`，逻辑矛盾。 |
| M094-S004 | “最安全”没有客观可查询定义，FOFA 无安全评分字段。 |
| M095-S010 | 运行中容器的实时内存使用率属于监控数据，网络空间测绘索引不包含，且题面明确缺少监控数据或运行时权限。 |
