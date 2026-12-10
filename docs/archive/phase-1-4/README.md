# Phase 1–4 归档：v0.2.0-mvp「MVP 核心闭环」

> **状态：** 已完成（2026-11-22），冻结。  
> **来源：** git 提交 `7f775ff` 的 ROADMAP「Phase 1–4」小节；该小节在 `948ce7b` 被并入版本表，此处从历史恢复。  
> **详细记录：** [../mvp/DEVELOPMENT_PLAN.md](../mvp/DEVELOPMENT_PLAN.md)（Phase 1–4 开发计划与交付）、[../mvp/MVP_SPEC.md](../mvp/MVP_SPEC.md) §8（验收标准）、[../mvp/TECHNICAL_DECISIONS.md](../mvp/TECHNICAL_DECISIONS.md)（技术选型）。

## 阶段结果

- Phase 1：Workspace / Project / Task / File / 文件继承与引用、Alembic、测试基础。
- Phase 2：Conversation、Provider 适配（OpenAI / DeepSeek / Ollama）、流式响应。
- Phase 3：确定性 Execution Pipeline、状态机、Scheduler、快照、Artifact 版本、Skill Library、受控工具、SSE。
- Phase 4：Home 统计、Project Overview、Library 筛选排序、运行历史、Docker 生产/开发栈、备份恢复、Playwright E2E、文件预览、临时文件单轮化。

结论：**一次闭环能跑通已被证明**；Phase 5 开始回答“越用越值钱”。

## 为什么没有更细的规格

MVP 期的完整产品定义、范围、验收与开发记录已冻结在 [../mvp/](../mvp/INDEX.md)，只读。按现行「阶段归档只保留结果 + 链接」的规则，这里不重复正文。
