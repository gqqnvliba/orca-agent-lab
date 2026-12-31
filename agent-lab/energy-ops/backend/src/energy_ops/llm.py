"""CrewAI LLM 配置：复用本机 Anthropic 环境变量，或切 OpenAI 兼容服务商。"""
import os

from crewai import LLM


class GatewayLLM(LLM):
    """自定义网关模型（名字不在 litellm 模型表中）的适配。

    litellm 查不到模型信息时会判定不支持 function calling，
    导致 CrewAI 降级为 ReAct 文本协议（工具调用易解析失败+幻觉）。
    网关实测支持原生 tool_calls，这里强制声明。
    """

    def supports_function_calling(self) -> bool:
        return True


def build_llm() -> LLM:
    provider = os.environ.get("OPS_LLM_PROVIDER", "anthropic").lower()

    if provider == "anthropic":
        # ANTHROPIC_MODEL 可能是本地网关的自定义名（如 workbuddy-ai/xxx），
        # 走 anthropic/ 前缀强制 LiteLLM 用 Anthropic 协议 + 自定义 base_url
        model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-6")
        if "/" in model and not model.startswith("anthropic/"):
            model = f"anthropic/{model}"
        return GatewayLLM(
            model=model,
            base_url=os.environ.get("ANTHROPIC_BASE_URL") or None,
            api_key=os.environ.get("ANTHROPIC_AUTH_TOKEN")
            or os.environ.get("ANTHROPIC_API_KEY"),
            temperature=0.3,
            context_window_size=128000,
        )

    # OpenAI 兼容：DeepSeek / 通义 / Ollama / vLLM 等
    return LLM(
        model=os.environ.get("OPS_LLM_MODEL", "deepseek-chat"),
        base_url=os.environ.get("OPS_LLM_BASE_URL", "https://api.deepseek.com/v1"),
        api_key=os.environ.get("OPS_LLM_API_KEY", ""),
        temperature=0.3,
        context_window_size=int(os.environ.get("OPS_LLM_CONTEXT_WINDOW", "64000")),
    )
