"""Provider-neutral assistant requests and responses."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict = field(default_factory=dict)


@dataclass(frozen=True)
class LLMResponse:
    tool_calls: tuple[ToolCall, ...] = ()
    text: str = ""
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(Protocol):
    def complete(self, messages: list[dict], tools: set[str], timeout: float) -> LLMResponse: ...
