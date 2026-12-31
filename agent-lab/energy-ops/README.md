# Energy Ops Agent（新能源运维 Agent）

CrewAI 多角色运维助手：光伏 + 储能电站「告警 → 诊断 → 工单 → 日报」全链路。

- **后端** FastAPI + CrewAI v1.15，SSE 流式对话，端口 8300
- **沙箱** `code_exec` 工具：子进程执行 Python（-I 隔离模式、512MB 内存上限、CPU 限时、10s 超时、禁 os/sys/open/eval），`data` 变量自动注入电站数据
- **Skills**（SKILL.md 规范，渐进式披露）：`skill_list` 列出技能名+描述，`load_skill` 按需加载全文
  - `inverter-fault-diagnosis` 逆变器故障诊断（根因对照表）
  - `battery-safety-response` 储能电池安全处置（分级响应、红线）
- **意图路由**：命中运维关键词（巡检/日报/故障…）→ 4 角色 Crew；否则单 agent 对答
- **前端** React + Vite 聊天页，端口 5174，展示 Crew 启动状态

## 结构

```
backend/
├── pyproject.toml
├── data/                  # mock 电站数据（埋了故障点）+ 工单库
└── src/energy_ops/
    ├── server.py          # FastAPI + SSE + 意图路由
    ├── crew.py            # 4 角色 Agent 定义
    ├── llm.py             # Anthropic / OpenAI 兼容配置
    ├── config/            # agents.yaml / tasks.yaml
    ├── tools/local.py     # station_data / weather / ticket_system / code_exec / skill_list / load_skill
    └── skills/            # SKILL.md 技能库
frontend/                  # React 聊天界面
```

## 运行

```bash
# 后端（复用本机 Anthropic 环境变量；或 OPS_LLM_PROVIDER=openai + OPS_LLM_* 切 DeepSeek 等）
cd backend
uv run uvicorn energy_ops.server:app --host 0.0.0.0 --port 8300

# 前端
cd frontend
npm install && npm run dev
# 打开 http://localhost:5174
```

## 试一试

- 「今日巡检，出一份运维日报」→ 完整 Crew 流程（mock 数据埋了：INV-02 离线、STR-3B 发电低、BAT-B 温度 51.2°C）
- 「逆变器都正常吗？」→ 单 agent + 工具对答
