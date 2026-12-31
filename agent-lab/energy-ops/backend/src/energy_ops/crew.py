"""CrewAI Agent 定义：4 角色 + 沙箱 + Skill 工具。"""
from crewai import Agent
from crewai.project import CrewBase, agent

from .llm import build_llm
from .tools.local import ALL_TOOLS


@CrewBase
class OpsCrew:
    """新能源电站运维团队。agents.yaml / tasks.yaml 位于 config/ 目录。

    注：CrewAI v1.15 的 CrewBase 不再自动注入 .agents/.tasks 集合，
    Agent 实例通过 @agent 方法直接获取；llm 需显式传给每个 Agent。
    """

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    def _make(self, key: str, tools: list) -> Agent:
        return Agent(
            config=self.agents_config[key],
            tools=tools,
            llm=build_llm(),
            verbose=True,
        )

    @agent
    def monitor(self) -> Agent:
        return self._make(
            "monitor", [t for t in ALL_TOOLS if t.name in ("station_data", "code_exec")]
        )

    @agent
    def diagnoser(self) -> Agent:
        return self._make(
            "diagnoser",
            [t for t in ALL_TOOLS if t.name in ("station_data", "weather", "code_exec", "skill_list", "load_skill")],
        )

    @agent
    def dispatcher(self) -> Agent:
        return self._make("dispatcher", [t for t in ALL_TOOLS if t.name == "ticket_system"])

    @agent
    def reporter(self) -> Agent:
        return self._make("reporter", [])
