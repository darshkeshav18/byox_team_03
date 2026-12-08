"""Scriptable provider for keyless tests and demos."""

from collections import deque
from collections.abc import Callable, Iterable

from backend.services.chat.llm.base import LLMResponse


class FakeProvider:
    def __init__(
        self,
        script: Iterable[LLMResponse] = (),
        demo_reply: Callable[[list[dict]], LLMResponse] | None = None,
    ):
        self.script = deque(script)
        self.demo_reply = demo_reply

    def complete(self, messages: list[dict], tools: set[str], timeout: float) -> LLMResponse:
        if self.script:
            return self.script.popleft()
        if self.demo_reply is not None:
            return self.demo_reply(messages)
        return LLMResponse(text="Try asking about spending, budgets, subscriptions, or savings goals.")
