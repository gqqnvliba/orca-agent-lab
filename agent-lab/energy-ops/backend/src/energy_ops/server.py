"""Agent 服务入口：FastAPI + SSE。

- POST /api/chat/stream  SSE 流式对话
- GET  /api/health       健康检查
- GET  /api/skills       当前可用技能列表
- GET  /api/tickets      工单列表
"""
import asyncio
import json
from pathlib import Path

import yaml
from crewai import Agent, Crew, Process, Task
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from .crew import OpsCrew
from .llm import build_llm
from .tools.local import ALL_TOOLS, TICKETS_FILE, SkillListTool

app = FastAPI(title="Energy Ops Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 进程级会话记忆
CHAT_HISTORY: dict[str, list[dict]] = {}
MAX_HISTORY = 20

_ops = OpsCrew()
_TASKS_CONFIG = yaml.safe_load(
    (Path(__file__).parent / "config" / "tasks.yaml").read_text(encoding="utf-8")
)


class ChatRequest(BaseModel):
    sessionId: str | None = None
    message: str


def _extract_final(crew_output) -> str:
    raw = getattr(crew_output, "raw", None)
    if raw:
        return str(raw)
    tasks_out = getattr(crew_output, "tasks_outputs", None) or []
    if tasks_out:
        return str(tasks_out[-1].raw)
    return str(crew_output)


def _history_text(history: list[dict]) -> str:
    if not history:
        return ""
    recent = history[-MAX_HISTORY:]
    lines = "\n".join(
        f"{'用户' if m['role'] == 'user' else '助手'}: {m['content'][:400]}"
        for m in recent
    )
    return f"\n\n【此前对话上下文】\n{lines}\n"


def run_crew_sync(user_message: str, history: list[dict]) -> str:
    """组装并运行一次运维 Crew（监控→诊断→工单→日报）。返回最终报告。"""
    agents = {
        "monitor": _ops.monitor(),
        "diagnoser": _ops.diagnoser(),
        "dispatcher": _ops.dispatcher(),
        "reporter": _ops.reporter(),
    }
    cfg = _TASKS_CONFIG
    hx = _history_text(history)

    tasks = [
        Task(
            description=cfg["monitor_task"]["description"] + hx + f"\n【本次用户请求】\n{user_message}",
            expected_output=cfg["monitor_task"]["expected_output"],
            agent=agents["monitor"],
        ),
        Task(
            description=cfg["diagnosis_task"]["description"],
            expected_output=cfg["diagnosis_task"]["expected_output"],
            agent=agents["diagnoser"],
        ),
        Task(
            description=cfg["dispatch_task"]["description"],
            expected_output=cfg["dispatch_task"]["expected_output"],
            agent=agents["dispatcher"],
        ),
        Task(
            description=cfg["report_task"]["description"],
            expected_output=cfg["report_task"]["expected_output"],
            agent=agents["reporter"],
        ),
    ]
    # 上下文链：后续任务都能看到前面的产出
    tasks[1].context = [tasks[0]]
    tasks[2].context = [tasks[1]]
    tasks[3].context = [tasks[0], tasks[1], tasks[2]]

    crew = Crew(agents=list(agents.values()), tasks=tasks, process=Process.sequential, verbose=True)
    return _extract_final(crew.kickoff())


def run_chat_agent(message: str, history: list[dict]) -> str:
    """单 agent 对答：带全部工具（含沙箱与技能）。"""
    agent = Agent(
        role="新能源电站运维助手",
        goal="友好解答用户关于电站运维的问题，可查询电站数据、天气、使用技能和沙箱",
        backstory=(
            "你是示范光伏储能电站的运维助手。你可以："
            "station_data 查电站数据；weather 查天气；ticket_system 管工单；"
            "code_exec 在沙箱里写 Python 分析数据（变量 data 已注入）；"
            "skill_list / load_skill 使用技能（处理逆变器故障、电池安全类问题前先加载对应技能）。"
            "非运维问题也礼貌回答。"
        ),
        tools=ALL_TOOLS,
        llm=build_llm(),
        verbose=True,
    )
    task = Task(
        description=f"回答用户问题：{message}" + _history_text(history),
        expected_output="简洁、准确的中文回答；如调用了工具，说明依据。",
        agent=agent,
    )
    crew = Crew(agents=[agent], tasks=[task], verbose=True)
    return _extract_final(crew.kickoff())


def classify_intent(message: str) -> str:
    keywords = ("巡检", "检查", "日报", "告警", "异常", "诊断", "故障", "工单", "发电", "逆变", "储能", "电池", "天气", "状态", "组串")
    return "ops" if any(k in message for k in keywords) else "chat"


async def chat_stream(req: ChatRequest):
    q: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    session_id = req.sessionId or "default"

    def emit(kind: str, data: str):
        loop.call_soon_threadsafe(q.put_nowait, (kind, data))

    def worker():
        try:
            history = CHAT_HISTORY.setdefault(session_id, [])
            history.append({"role": "user", "content": req.message})

            if classify_intent(req.message) == "ops":
                emit("status", "🏭 启动运维 Crew（监控 → 诊断 → 工单 → 日报）…")
                final = run_crew_sync(req.message, history[:-1])
            else:
                emit("status", "💬 单 agent 应答…")
                final = run_chat_agent(req.message, history[:-1])

            history.append({"role": "assistant", "content": final})
            for i in range(0, len(final), 40):
                emit("token", final[i : i + 40])
                asyncio.run_coroutine_threadsafe(asyncio.sleep(0.01), loop).result()
            emit("done", session_id)
        except Exception as e:  # noqa: BLE001
            emit("error", f"服务异常：{e}")
        finally:
            emit("__end__", "")

    async def stream():
        import threading

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        while True:
            kind, data = await q.get()
            if kind == "__end__":
                break
            yield {"event": kind, "data": json.dumps({"text": data}, ensure_ascii=False)}

    return stream()


@app.post("/api/chat/stream")
async def chat_stream_endpoint(req: ChatRequest):
    return EventSourceResponse(await chat_stream(req))


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/skills")
async def skills():
    return json.loads(SkillListTool()._run())


@app.get("/api/tickets")
async def tickets():
    return json.loads(TICKETS_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8300)
