# ADR-0019: 网页资料接入：显式静态抓取入库与 SSRF 安全边界

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-17
- **阶段：** Phase 9（v0.7.0 · 内核体验与信任闭环）
- **相关：** [ADR-0003](0003-content-addressed-files.md)、[ADR-0017](0017-opinionated-core-and-thin-extension-seams.md)、[`backend/app/modules/file/url_importer.py`](../../backend/app/modules/file/url_importer.py)

## 背景

用户在整理项目资料或任务上下文时，常需要引用在线技术文档、规范或网页文章。面临两种接入方式的选择：

1. **在对话内核内置隐式“模型联网爬虫工具”**：对话过程中由模型实时抓取外网页面；但这会让每次对话的上下文来源漂移（网页变了就无法复现）、难以进入内容寻址资料库与知识库切片治理，也难以在统一规则下控制外网访问风险。
2. **显式静态抓取入库**：由用户在资料库或任务来源栏输入 URL，后端单次抓取正文转为 Markdown 并作为普通 `File` 存入资料库。

## 决策

1. **内核仅支持显式静态 URL 抓取入库**
   - 新增 `POST /api/v1/files/import-url` 与前端 `UrlImportModal`，仅在用户主动操作时发起抓取，通过 `lxml.html` 剥离导航/脚本/页脚等噪声节点，提取正文并转为干净 Markdown 文件，交由既有内容寻址存储（[ADR-0003](0003-content-addressed-files.md)）落为标准 `File`，可选同时挂载到指定项目或任务。
   - 网页入库后自动与本地上传文件享有完全一致的索引、分块、预览、[S#] 引用与删除引用保护语义。

2. **安全边界与防 SSRF 硬约束**
   - 仅允许 `http` 与 `https` 协议，禁止任意本机协议或端口探测。
   - 解析目标域名 IP 并严格拦截私网、回环（`127.0.0.0/8` / `::1`）、链路本地与保留网段（包含 HTTP 重定向每一跳的目标校检）。
   - 限制最大响应字节（5MB）、最大重定向次数（5 次）与抓取超时（15s），失败显式报错而不静默返回空文档。

3. **实时动态检索分工**
   - 将“模型按需实时联网搜索/读取外部活网页”归入外部能力边界，后续由 [ADR-0017](0017-opinionated-core-and-thin-extension-seams.md) 定义的 MCP Client 扩展缝接入，而非硬编码进内核对话工具集。

## 后果

- **得到**：网页资料一旦入库即成为可离线复现、可索引切片、可逐句核对引用的稳定静态资产，且通过严格的 SSRF 拦截守住本地部署安全底线。
- **失去**：无法抓取重度依赖客户端 JS 异步渲染（SPA）才能出正文的网页，也不会自动同步原网页后续的在线更新（需用户重新导入）。
- **重评估时机**：当后续需要支持认证内网知识库或无头浏览器渲染抓取时，应在独立扩展/MCP Server 中实现而非放宽内核 URL 导入的 SSRF 限制。

## 参考

- [`backend/app/modules/file/url_importer.py`](../../backend/app/modules/file/url_importer.py)
- [`backend/app/modules/file/service.py`](../../backend/app/modules/file/service.py)
- [`frontend/src/components/UrlImportModal.vue`](../../frontend/src/components/UrlImportModal.vue)

## 修订记录（2027-01-01）

- **v1.0.0**：SSRF 防护加固为 `not ip.is_global` 严格判定、IPv6 映射地址解包、IP Pinning + HTTPS SNI 防 DNS Rebinding，以及 `30s` 整次抓取总截止时间。
