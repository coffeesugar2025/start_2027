"""Typed contracts exchanged between the supervisor and specialist agents."""
from typing import Any, Literal
from pydantic import BaseModel, Field, ConfigDict


class SupervisorPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_agents: list[Literal["log", "database", "infrastructure"]] = Field(min_length=1)
    investigation_focus: str = Field(min_length=5, max_length=800)


class AgentFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent: Literal["log", "database", "infrastructure"]
    summary: str = Field(min_length=5, max_length=1200)
    observations: list[str] = Field(default_factory=list, max_length=20)
    anomalies: list[str] = Field(default_factory=list, max_length=20)
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_checks: list[str] = Field(default_factory=list, max_length=10)
    raw_tool_result: dict[str, Any] | None = None


class IncidentAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    severity: Literal["low", "medium", "high", "critical"]
    root_cause_hypothesis: str = Field(min_length=5, max_length=1600)
    evidence: list[str] = Field(min_length=1, max_length=30)
    recommended_action: str = Field(min_length=5, max_length=1200)
    confidence: float = Field(ge=0.0, le=1.0)
    remediation_requires_approval: Literal[True] = True
