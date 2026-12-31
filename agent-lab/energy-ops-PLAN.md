# 新能源运维 Agent 规划（CrewAI）

> 2026-12-31 规划。光伏+储能电站智能运维助手。

## 场景

从告警到处置建议的完整链路：

```
电站数据(发电量/设备状态) → 异常检测 → 故障诊断(结合天气) → 工单生成 → 值班日报
```

## 为什么 CrewAI

多角色流水线 + 各角色各查各的工具，正是 CrewAI 的甜区；不需要 LangGraph 的显式状态机。

用 v1.15.x（2026-12，最新）特性：
- **Crew 角色协作**：监控员→诊断师→工单专员→报告官 四角色接力
- **Tools**：电站数据、天气、工单系统
- **Memory（新版统一 Memory API）**：跨会话积累设备故障档案

## 四个角色

1. **监控值班员 Monitor** — 拉实时数据，识别异常（发电量骤降/设备离线/温度异常），输出异常清单
2. **故障诊断师 Diagnoser** — 根因分析，调天气工具区分"沙尘天气导致发电低"vs"真故障"，结合 Memory 历史故障
3. **工单专员 Dispatcher** — 按严重级别派单：紧急(安全类)立即 / 一般排计划检修；含建议步骤
4. **报告官 Reporter** — 汇总当日运维日报（值班长格式）

## 工具（自定义 BaseTool）

- `StationDataTool` — 读模拟电站数据（发电量、逆变器/汇流箱/PCS 状态）；先 mock JSON，留真实 API 接口
- `WeatherTool` — 电站所在地天气；先 mock，二期接和风/OpenWeather
- `TicketTool` — 工单创建/查询；本地 JSON 当工单库
- `KnowledgeTool` — 设备手册检索（二期可选）

流程：sequential Crew 起步；二期需要"紧急告警快车道"时升级 Flow + 路由。

## 结构

```
agent-lab/
└── energy-ops/
    ├── pyproject.toml          # uv 管理
    ├── data/
    │   ├── station.json        # 模拟电站数据（埋 2-3 个故障点）
    │   └── tickets.json        # 工单存储
    ├── src/energy_ops/
    │   ├── main.py
    │   ├── crew.py             # 4 Agent + Task 编排
    │   ├── config/
    │   │   ├── agents.yaml
    │   │   └── tasks.yaml
    │   └── tools/
    │       ├── station.py
    │       ├── weather.py
    │       └── ticket.py
    └── README.md
```

## 技术要点

- Python 3.13.7 ✅（CrewAI 支持 3.10–3.13），`uv` + `crewai[tools]`
- LLM 走 LiteLLM：DeepSeek/通义（OpenAI 兼容）或复用本地 Anthropic 环境变量
- `memory=True` 让诊断师回忆历史故障
- 日报用 Pydantic 结构化输出，便于接 web 界面

## 步骤

1. uv init + 装 crewai[tools]，验证 LLM 连通
2. mock 数据（埋故障：逆变器离线、组串发电低、电池仓温度偏高）
3. 实现 3 个工具（纯本地读写）
4. agents.yaml / tasks.yaml 四角色编排
5. 跑通端到端 → 运维日报 + 工单
6. 二期：真实天气 API、Flow 路由、故障知识库

## 待确认

- [ ] LLM：DeepSeek 还是 Anthropic 环境变量？
- [ ] 场景偏好：默认光伏+储能；风电/充电桩可换
