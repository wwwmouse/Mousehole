# ADR-0003: 文件内容寻址与继承/引用分离

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-22
- **阶段：** Phase 1
- **相关：** DATA_MODEL.md §4–5、ARCHITECTURE.md

## 背景

同一份资料可能被多个 Project/Task 使用；用户要求“文件只存一份”，且上传到 Library 不等于所有 Task 可读。删除、复用、私有文件都需要明确规则。

## 决策

- 文件按内容寻址：storage_key + content_hash，同内容复用同一 File 记录，不重复落盘。
- 存储与引用分离：files 表保存文件本身，引用关系单独表达。
- 项目私有文件：owner_project_id + is_temporary；同名同内容上传按内容寻址复用。
- 删除前检查引用；无引用/无快照的私有文件才清理。
- 上传到 Library 时，若相同内容已是私有文件，复用并提升为全局文件。

## 后果

- 去重与复用天然成立；Artifact 导出到 Library 也复用同一 File。
- 删除语义必须显式：有引用时返回明确错误，不静默删除。
- 引用关系是查询热点，需要索引；规则变更必须同步 DATA_MODEL。
- 内容哈希依赖解析稳定性；文件内容不变则哈希稳定。

## 参考

- DATA_MODEL.md §4 文件、§5 项目私有文件
- ARCHITECTURE.md 文件继承与引用

## 修订记录（2027-01-01）

- **v0.9.2–v1.0.0**：文件删除引用检查扩展覆盖 `SkillFile`（存在引用时返回 `409`）；`GET /api/v1/files/{id}/raw` 强制设置 `X-Content-Type-Options: nosniff` 与 `Content-Security-Policy: default-src 'none'; sandbox`，并对 HTML / SVG 强制 `Content-Disposition: attachment`。
