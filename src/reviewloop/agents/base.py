from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel


class AgentTask(BaseModel):
    step: str
    prompt: str
    skills: list[str]
    workdir: Path
    output_schema: type[BaseModel]
    timeout_s: int
    model: str | None = None
    effort: Literal["low", "medium", "high"] | None = None


class AgentResult(BaseModel):
    output: BaseModel


class AgentAdapter(Protocol):
    name: str

    def check_auth(self) -> None: ...

    def run(self, task: AgentTask) -> AgentResult:
        """One agent run; the repair loop lives in agents/runner.py."""
        ...
