from pydantic import BaseModel, Field


class AgentCard(BaseModel):
    agent_name: str
    display_name: str
    role: str
    supports_local_execution: bool = False
    supported_task_kinds: list[str] = Field(default_factory=list)
    description: str
