# Agent 框架选型笔记

> 更新于 2026-12-31。个人常用：**LangGraph + DeepAgents**。

## 我的主力

- **LangGraph** — 图编排层：显式状态机、checkpoint 持久化、断点恢复、human-in-the-loop。生产级复杂工作流的事实标准。
- **DeepAgents** — LangChain 官方在 `create_agent` 之上的 opinionated 层：虚拟文件系统、子 agent、上下文管理（todo plan）、Skills。对标 Claude Code 架构的 long-horizon harness。衍生项目 DeepAgents Code（终端编码 agent）。
  - 关系：LangGraph = 图运行时 → `create_agent` = 最小 agent 壳 → DeepAgents = 重装整合层。

## 厂商官方 SDK

| 框架 | 出品方 | 特点 |
| --- | --- | --- |
| Claude Agent SDK | Anthropic | 与 Claude Code 同一套工具/循环；强在代码执行、文件操作类 agent |
| OpenAI Agents SDK | OpenAI | 极薄：agents + tools + handoffs + guardrails；最快上线 |
| Google ADK | Google | Python/Java；绑定 Gemini / Vertex |
| Microsoft Agent Framework | 微软 | AutoGen 已归档，此为官方继任者；.NET/Python，Azure 栈首选 |

## 多 agent 协作

- **CrewAI** — 角色制团队 + Flows 管控流程；多角色默认对话 token 偏高。
- **AgentScope** — 阿里出品，企业级、Java 支持、多协议。
- **LlamaIndex** — 数据/文档/RAG 型 agent。

## 轻量 / 低抽象层

- **PydanticAI** — 类型安全、结构化输出校验、依赖注入；生产解析失败率低。
- **smolagents**（HF）— code-first：模型写 Python 调工具（沙箱执行）；核心 ~1000 行。
- **Vercel AI SDK** — TS 轻封装，一套 API 通吃多家模型。
- **Mastra** — TS-first，自带 memory / evals / tracing；TS 项目的 LangGraph 平替。

## 状态 / 记忆

- **Letta**（MemGPT 继任）— agent 自身持久记忆与状态管理。

## 选型速查

| 场景 | 推荐 |
| --- | --- |
| 显式可控的持久化工作流、需要审批 | LangGraph |
| 开箱即用 long-horizon / 文件系统研究 agent | DeepAgents / Claude Agent SDK |
| 绑定某家模型 | 对应厂商 SDK |
| 角色制多 agent 业务流程 | CrewAI |
| Python 类型安全、结构化输出 | PydanticAI |
| 极简 code-first 实验 | smolagents |
| TypeScript 项目 | Mastra / Vercel AI SDK |
| 微软/Azure 新项目 | Microsoft Agent Framework（不要新起 AutoGen） |

## 备注

- 任务只是"一次模型调用 + 两个工具"时，可能不需要框架。
- 无官方中立基准；有实测称框架间成功率可差到 56%、账单差 5 倍（重编排框架 token 成本高于轻量 SDK）。
- 选型文章多为 SEO 站，星级对比表慎信。

## 参考链接

- [Best AI Agent Frameworks in 2026](https://www.agentlist.top/en/articles/best-ai-agent-framework-2026/)
- [LangGraph vs CrewAI vs OpenAI Agents SDK](https://acta.ai/blogs/langgraph-vs-crewai-vs-openai-agents-sdk)
- [AI agent frameworks compared](https://orkio.si/blog/ai-agent-frameworks)
- [智能体框架选型（Claude Agent SDK / LangGraph / Deep Agents / CrewAI 等）](https://blog.csdn.net/a15380920/article/details/170140766)
- [LangChain vs LangGraph vs Deep Agents](https://agent.csdn.net/6a17f07610ee7a33f27606c5.html)
- [Agent Harness 框架 2026 按用途选](https://www.163.com/dy/article/LFADLOJD051189P5.html)
- [深度对比流行开源 Agent 框架（Agno / SmolAgents / Mastra / PydanticAI 等）](https://cloud.tencent.com/developer/article/2520115)
- [Agentic AI: 8 个开源框架对比](https://blog.csdn.net/m0_59235945/article/details/147401619)
