"""Expose the orchestrator's roster and its planning step. No model is called."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.agents.orchestrator import Orchestrator
from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/agents", tags=["agents"], dependencies=[Depends(get_current_user)])


class PlanRequest(BaseModel):
    task: str = Field(min_length=1, max_length=12000)


@router.get("")
def roster():
    return {"specialists": [agent.name for agent in Orchestrator().agents]}


@router.post("/plan")
def plan(request: PlanRequest):
    """Say which specialists would contribute guidance. Nothing is executed."""
    result = Orchestrator().plan_task(request.task)
    return {"assignments": [{"agent": item.agent_name, "guidance": item.guidance} for item in result.assignments]}
