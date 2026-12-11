from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from agent_app.auth import ADMIN, Principal

from .domain import CnbError
from .plugin import CnbPlugin


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectBody(Body):
    title: str = Field(min_length=1, max_length=200)
    customer: str = Field(default="", max_length=200)
    kind: str = Field(default="project", pattern=r"^(project|area|resource|inbox)$")
    timezone: str = Field(default="Asia/Ho_Chi_Minh", max_length=64)
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    revision: int | None = Field(default=None, ge=1)
    status: str = Field(default="active", pattern=r"^(active|archived)$")


class EventBody(Body):
    project_id: str = Field(min_length=1, max_length=128)
    conversation_id: str = Field(min_length=1, max_length=128)
    message_id: str = Field(min_length=1, max_length=300)
    sender_id: str = Field(default="owner", max_length=300)
    sender_name: str = Field(default="", max_length=300)
    body: str = Field(min_length=1, max_length=100_000)
    source_at: str = Field(default="", max_length=80)


class SourceBody(Body):
    project_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=2_000_000)
    format: str = Field(default="text", pattern=r"^(txt|md|text)$")


class ConversationBody(Body):
    project_id: str = Field(min_length=1, max_length=128)
    channel: str = Field(min_length=1, max_length=64)
    thread_id: str = Field(min_length=1, max_length=300)
    is_group: bool = False
    title: str = Field(default="", max_length=300)
    listen: bool = False
    respond: bool = False


def routes(plugin: CnbPlugin) -> APIRouter:
    router = APIRouter()

    def actor(request: Request, project_id: str | None = None):
        principal = getattr(request.state, "principal", None)
        subject = getattr(principal, "subject", "")
        if not subject or not isinstance(principal, Principal) or ADMIN not in principal.scopes:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Cần đăng nhập owner.")
        return plugin.owner(subject, project_id=project_id)

    async def guarded(work):
        try:
            return await work
        except CnbError as err:
            raise HTTPException(err.status, str(err)) from err

    @router.get("/dashboard")
    async def dashboard(request: Request) -> dict[str, Any]:
        return await guarded(plugin.dashboard(actor(request)))

    @router.get("/projects")
    async def projects(request: Request) -> dict[str, Any]:
        return {"projects": await guarded(plugin.projects(actor(request)))}

    @router.post("/projects", status_code=status.HTTP_201_CREATED)
    async def create_project(body: ProjectBody, request: Request) -> dict[str, Any]:
        return await guarded(plugin.create_project(actor(request), body.model_dump(exclude_none=True)))

    @router.patch("/projects/{project_id}")
    async def update_project(project_id: str, body: ProjectBody, request: Request) -> dict[str, Any]:
        if body.revision is None:
            raise HTTPException(422, "Cần revision hiện tại.")
        return await guarded(plugin.update_project(actor(request, project_id), project_id, body.model_dump()))

    @router.get("/events")
    async def events(request: Request, project_id: str | None = None, limit: int = 50) -> dict[str, Any]:
        return {
            "events": await guarded(
                plugin.events(actor(request, project_id), project_id=project_id, limit=limit)
            )
        }

    @router.post("/events", status_code=status.HTTP_202_ACCEPTED)
    async def event(body: EventBody, request: Request) -> dict[str, Any]:
        return await guarded(plugin.ingest_admin_event(actor(request, body.project_id), body.model_dump()))

    @router.post("/sources", status_code=status.HTTP_202_ACCEPTED)
    async def source(body: SourceBody, request: Request) -> dict[str, Any]:
        return await guarded(plugin.source(actor(request, body.project_id), body.model_dump()))

    @router.get("/conversations")
    async def conversations(request: Request) -> dict[str, Any]:
        return {"conversations": await guarded(plugin.conversations(actor(request)))}

    @router.post("/conversations", status_code=status.HTTP_201_CREATED)
    async def create_conversation(body: ConversationBody, request: Request) -> dict[str, Any]:
        return await guarded(plugin.create_conversation(actor(request, body.project_id), body.model_dump()))

    @router.get("/inbox")
    async def inbox(request: Request, state: str = "open") -> dict[str, Any]:
        if state not in {"open", "resolved", "dismissed"}:
            raise HTTPException(422, "state không hợp lệ.")
        return {"items": await guarded(plugin.inbox(actor(request), state))}

    @router.get("/tasks")
    async def tasks(request: Request, state: str = "") -> dict[str, Any]:
        return {"tasks": await guarded(plugin.tasks(actor(request), state))}

    return router
