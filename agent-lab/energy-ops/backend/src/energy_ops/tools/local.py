import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import resource
from pathlib import Path

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# 文件位置：<backend>/data 与 <backend>/skills；本文件位于 backend/src/energy_ops/tools/
_BACKEND_ROOT = Path(__file__).resolve().parents[3]
_DATA_DIR = Path(os.environ.get("ENERGY_OPS_DATA", _BACKEND_ROOT / "data"))
DATA_DIR = _DATA_DIR if _DATA_DIR.name == "data" else _DATA_DIR / "data"
SKILLS_DIR = Path(os.environ.get("ENERGY_OPS_SKILLS", _BACKEND_ROOT / "skills"))
STATION_FILE = DATA_DIR / "station.json"
TICKETS_FILE = DATA_DIR / "tickets.json"


# ---------------------------------------------------------------- station

class StationDataInput(BaseModel):
    query: str = Field(
        ...,
        description=(
            "要查询的内容，可选值："
            "'overview'（电站概况+发电汇总）、"
            "'inverters'（逆变器列表）、"
            "'strings'（组串列表）、"
            "'bess'（储能系统：PCS+电池仓）、"
            "'weather'（当地天气）、"
            "'all'（全部原始数据）"
        ),
    )


class StationDataTool(BaseTool):
    name: str = "station_data"
    description: str = (
        "查询示范光伏储能电站的实时运行数据：发电量、逆变器/组串/储能(PCS、电池仓)状态、"
        "当地天气。用 query 参数指定查哪部分，例如 'inverters'。"
    )
    args_schema: type = StationDataInput

    def _run(self, query: str = "all") -> str:
        data = json.loads(STATION_FILE.read_text(encoding="utf-8"))
        q = query.strip().lower()
        if q in ("overview", "概况"):
            invs = data["station"]["units"]["inverters"]
            total_kw = sum(i["output_kw"] for i in invs)
            online = sum(1 for i in invs if i["status"] == "running")
            bess = data["station"]["units"]["bess"]
            rooms = bess["battery_rooms"]
            return json.dumps({
                "station": data["station"]["name"],
                "capacity_mw": data["station"]["capacity_mw"],
                "inverters_online": f"{online}/{len(invs)}",
                "pv_output_kw": total_kw,
                "bess_power_kw": sum(p["power_kw"] for p in bess["pcs"]),
                "battery_soc_pct": [r["soc_pct"] for r in rooms],
                "weather": data["weather"]["summary"],
            }, ensure_ascii=False)
        key_map = {
            "inverters": ["station", "units", "inverters"],
            "strings": ["station", "units", "strings"],
            "bess": ["station", "units", "bess"],
            "weather": ["weather"],
        }
        if q in key_map:
            node = data
            for k in key_map[q]:
                node = node[k]
            return json.dumps(node, ensure_ascii=False)
        return json.dumps(data, ensure_ascii=False)


# ---------------------------------------------------------------- weather

class WeatherInput(BaseModel):
    question: str = Field(..., description="想了解的天气方面，如 '对发电的影响'、'未来趋势'")


class WeatherTool(BaseTool):
    name: str = "weather"
    description: str = (
        "查询电站所在地（宁夏银川）的天气实况与预报，以及天气对光伏发电的影响分析。"
    )
    args_schema: type = WeatherInput

    def _run(self, question: str = "") -> str:
        data = json.loads(STATION_FILE.read_text(encoding="utf-8"))
        return json.dumps(data["weather"], ensure_ascii=False)


# ---------------------------------------------------------------- tickets

class TicketInput(BaseModel):
    action: str = Field(..., description="'create' 创建工单 或 'list' 查询工单")
    title: str = Field("", description="action=create 时的工单标题")
    severity: str = Field("normal", description="action=create 时：critical / major / normal")
    device: str = Field("", description="action=create 时的关联设备，如 INV-02")
    detail: str = Field("", description="action=create 时的工单详情与建议处置步骤")


class TicketTool(BaseTool):
    name: str = "ticket_system"
    description: str = (
        "运维工单系统。action='create' 创建工单（需 title、severity、device、detail）；"
        "action='list' 查询现有工单。"
    )
    args_schema: type = TicketInput

    def _run(self, action: str = "list", title: str = "", severity: str = "normal",
             device: str = "", detail: str = "") -> str:
        raw = TICKETS_FILE.read_text(encoding="utf-8").strip()
        tickets = json.loads(raw) if raw else []
        if action == "list":
            return json.dumps(tickets, ensure_ascii=False) or "[]"
        if action == "create":
            tid = f"WO-{len(tickets) + 1:04d}"
            ticket = {
                "id": tid,
                "title": title,
                "severity": severity,
                "device": device,
                "detail": detail,
                "status": "open",
                "created_at": "runtime",
            }
            tickets.append(ticket)
            TICKETS_FILE.write_text(
                json.dumps(tickets, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return f"工单已创建：{tid}（{severity}）{title}"
        return f"未知 action: {action}，请用 create 或 list"


# ---------------------------------------------------------------- sandbox

ALLOWED_TOP = {"json", "math", "statistics", "datetime", "itertools", "collections", "re"}

BAN_PATTERNS = [
    r"\bimport\s+os\b", r"\bimport\s+sys\b", r"\bimport\s+subprocess\b",
    r"\bimport\s+shutil\b", r"\bimport\s+socket\b", r"\bimport\s+pathlib\b",
    r"\bfrom\s+os\b", r"\bfrom\s+sys\b", r"\bfrom\s+subprocess\b", r"\bfrom\s+importlib\b",
    r"__import__", r"\beval\s*\(", r"\bexec\s*\(", r"\bopen\s*\(",
    r"\bcompile\s*\(", r"\bglobals\s*\(", r"\blocals\s*\(",
]


class CodeExecInput(BaseModel):
    code: str = Field(..., description="要执行的 Python 代码。可用变量 data（电站完整数据 JSON 已解析为 dict），print() 输出结果。禁止 import os/sys/subprocess、open、eval、exec。")


SANDBOX_RUNNER = textwrap.dedent("""\
    import json, sys
    __ban = ("os", "sys", "subprocess", "shutil", "socket", "pathlib", "importlib")
    class _Blocked:
        def __init__(self, name): self._name = name
        def __getattr__(self, item):
            raise ImportError(f"沙箱禁止使用模块 {self._name}.{item}")
    real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__
    def guarded(name, *a, **kw):
        root = name.split(".")[0]
        if root in __ban:
            raise ImportError(f"沙箱禁止 import {name}")
        return real_import(name, *a, **kw)
    data = json.loads(sys.argv[1])
    ns = {"data": data, "__builtins__": __builtins__}
    exec(compile(sys.stdin.read(), "<sandbox>", "exec"), ns)
""")


class CodeExecTool(BaseTool):
    name: str = "code_exec"
    description: str = (
        "Python 沙箱：执行代码分析电站数据。变量 data 已注入（电站完整数据 dict）。"
        "print() 输出即返回结果。适合统计、对比、趋势计算。"
        "禁止 import os/sys/subprocess、open/eval/exec，超时 10 秒会被终止。"
    )
    args_schema: type = CodeExecInput

    def _run(self, code: str) -> str:
        for pat in BAN_PATTERNS:
            if re.search(pat, code):
                return f"沙箱拒绝：代码包含被禁止的模式 {pat}"
        with tempfile.TemporaryDirectory(prefix="ops_sandbox_") as td:
            runner = Path(td) / "runner.py"
            runner.write_text(SANDBOX_RUNNER, encoding="utf-8")
            payload = STATION_FILE.read_text(encoding="utf-8")
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", str(runner), payload],
                    input=code.encode("utf-8"),
                    capture_output=True,
                    timeout=10,
                    cwd=td,
                    preexec_fn=_limit_resources,
                )
            except subprocess.TimeoutExpired:
                return "沙箱超时（>10s），已终止。请简化计算。"
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "replace")[-800:]
            return f"沙箱执行出错：\n{err}"
        out = proc.stdout.decode("utf-8", "replace").strip()
        return out[:4000] if out else "（无输出，请用 print() 打印结果）"


def _limit_resources():
    # 512MB 内存上限 + 15 秒 CPU 时间；仅 POSIX 生效
    try:
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
        resource.setrlimit(resource.RLIMIT_NPROC, (16, 16))
    except Exception:
        pass


# ---------------------------------------------------------------- skills

class SkillListInput(BaseModel):
    pass


class SkillListTool(BaseTool):
    name: str = "skill_list"
    description: str = "列出当前可用的技能（名称+描述+适用场景）。只有名称和描述，需要用时再用 load_skill 加载全文。"
    args_schema: type = SkillListInput

    def _run(self, **kwargs) -> str:
        skills = []
        if SKILLS_DIR.exists():
            for d in sorted(SKILLS_DIR.iterdir()):
                md = d / "SKILL.md"
                if not md.is_file():
                    continue
                meta = _parse_frontmatter(md)
                if meta:
                    skills.append({"name": meta.get("name", d.name), "description": meta.get("description", ""), "path": str(md)})
        if not skills:
            return "（当前没有可用技能）"
        return json.dumps(skills, ensure_ascii=False)


class SkillLoadInput(BaseModel):
    name: str = Field(..., description="要加载的技能名称（见 skill_list 返回）")


class SkillLoadTool(BaseTool):
    name: str = "load_skill"
    description: str = "按名称加载技能的完整指令内容（SKILL.md 正文）。在处理匹配场景的任务前先加载对应技能。"
    args_schema: type = SkillLoadInput

    def _run(self, name: str = "") -> str:
        name = name.strip().lower()
        if SKILLS_DIR.exists():
            for d in sorted(SKILLS_DIR.iterdir()):
                md = d / "SKILL.md"
                if md.is_file():
                    meta = _parse_frontmatter(md)
                    if meta and meta.get("name", "").lower() == name:
                        return md.read_text(encoding="utf-8")
        return f"未找到技能 '{name}'，请先用 skill_list 查看可用技能。"


def _parse_frontmatter(md: Path) -> dict | None:
    text = md.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return None
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta


ALL_TOOLS = [StationDataTool(), WeatherTool(), TicketTool(), CodeExecTool(), SkillListTool(), SkillLoadTool()]
