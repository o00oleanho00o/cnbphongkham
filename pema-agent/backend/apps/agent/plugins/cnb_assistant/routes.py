from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from agent_app.auth import ADMIN, Principal
from agent_app.plugins import PluginError
from agentcore import ModelError

from .assistant_profile import AssistantProfile
from .chat import OwnerChat
from .commitments import CommitmentService
from .connector_auth import ConnectorAdmin
from .digests import Digests
from .documents import DocumentService
from .domain import TRANSITIONS, CnbError
from .group_channels import GroupChannels
from .group_questions import GroupQuestions
from .inbox_review import InboxReview
from .intake import IntakeService
from .memory import MemoryService
from .owner_access import OwnerAccess
from .owner_conversations import OwnerConversations
from .owner_diagnostics import OwnerDiagnostics
from .people import PeopleService
from .plugin import CnbPlugin
from .processing import ProcessingService
from .project_briefs import ProjectBriefs
from .publications import Publications
from .question_results import QuestionResults
from .reminders import ReminderService
from .reports import ReportService
from .research import PublicResearch
from .work import WorkService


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


class ConversationChange(Body):
    revision: int = Field(ge=1)
    title: str = Field(default="", max_length=300)
    listen: bool = False
    respond: bool = False


class FactBody(Body):
    source_id: str = Field(min_length=1, max_length=128)
    line: int = Field(ge=1)
    line_end: int | None = Field(default=None, ge=1)
    quote: str = Field(min_length=1, max_length=10_000)
    statement: str = Field(min_length=1, max_length=10_000)
    kind: Literal["fact", "claim", "proposal", "inference", "decision", "preference"] = "claim"


class FactReview(Body):
    revision: int = Field(ge=1)
    status: Literal["confirmed", "rejected", "archived"]
    statement: str | None = Field(default=None, min_length=1, max_length=10_000)
    reason: str = Field(min_length=1, max_length=2000)


class FactSelection(Body):
    id: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1)


class FactBatchReview(Body):
    items: list[FactSelection] = Field(min_length=1, max_length=50)
    status: Literal["confirmed", "rejected"]
    reason: str = Field(min_length=1, max_length=2000)


class TaskBody(Body):
    title: str = Field(min_length=1, max_length=500)
    kind: Literal["owner", "human", "assessment"] = "owner"
    assignee_id: str | None = Field(default=None, max_length=128)
    due_at: AwareDatetime | None = None
    source_id: str | None = Field(default=None, max_length=128)
    line: int | None = Field(default=None, ge=1)
    quote: str = Field(default="", max_length=10_000)


class TaskChange(Body):
    revision: int = Field(ge=1)
    state: Literal["open", "in_progress", "waiting", "deferred", "reported_done", "completed", "canceled"]
    reason: str = Field(min_length=1, max_length=2000)


class CommitmentBody(Body):
    source_id: str = Field(min_length=1, max_length=128)
    line: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=10_000)
    promisor_id: str | None = Field(default=None, max_length=128)
    beneficiary: str = Field(default="", max_length=500)
    due_at: AwareDatetime | None = None
    due_confirmed: bool = False


class CommitmentChange(Body):
    revision: int = Field(ge=1)
    status: Literal["active", "fulfilled", "missed", "renegotiated", "canceled", "recorded"]
    reason: str = Field(min_length=1, max_length=2000)


class RequestChange(Body):
    revision: int = Field(ge=1)
    state: Literal["assessing", "accepted", "rejected", "deferred", "fulfilled", "closed"]
    reason: str = Field(min_length=1, max_length=2000)


class InboxChange(Body):
    revision: int = Field(ge=1)
    state: Literal["resolved", "dismissed"]
    reason: str = Field(min_length=1, max_length=2000)


class RetryEventBody(Body):
    revision: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=2000)


class ProcessingBody(Body):
    revision: int = Field(ge=1)
    paused: bool


class ChatBody(Body):
    message: str = Field(min_length=1, max_length=10_000)
    allow_actions: bool = False


class SavedChatBody(ChatBody):
    request_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class ReportBody(Body):
    period: str | None = Field(default=None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9:._-]+$")
    kind: Literal["snapshot", "daily", "weekly", "monthly"] | None = None
    anchor_date: date | None = None
    previous: bool = False
    refresh: bool = False


class PublicationBody(Body):
    conversation_id: str = Field(min_length=1, max_length=128)
    public_text: str = Field(min_length=1, max_length=1000)
    request_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class PublicationEdit(Body):
    conversation_id: str = Field(min_length=1, max_length=128)
    public_text: str = Field(min_length=1, max_length=1000)
    revision: int = Field(ge=1)


class PublicationVersion(Body):
    revision: int = Field(ge=1)


class PublicationApproval(PublicationVersion):
    review_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirm_all_members: bool


class PersonBody(Body):
    name: str = Field(min_length=1, max_length=200)
    aliases: str = Field(default="", max_length=500)
    role_label: Literal["staff", "customer", "partner", "stakeholder"] = "stakeholder"


class IdentityBody(Body):
    provider: Literal["zalo"] = "zalo"
    account: str = Field(min_length=1, max_length=128)
    external_id: str = Field(min_length=1, max_length=300)
    person_id: str = Field(min_length=1, max_length=128)
    is_owner: bool = False
    confirm_ownership: bool = False


class ConnectorAccountBody(Body):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,57}$")
    label: str = Field(min_length=1, max_length=100)


class ConnectorAccountChange(Body):
    enabled: bool


class GroupPolicyBody(Body):
    project_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=300)
    mode: Literal["off", "listen", "reply"]
    revision: int | None = Field(default=None, ge=1)
    reply_note: str = Field(default="", max_length=8000)
    confirm_sharing: bool = False
    expires_days: int = Field(default=30, ge=1, le=90)
    role_in_group: str = Field(default="", max_length=1000)
    tone_in_group: Literal["inherit", "professional", "friendly", "concise"] = "inherit"


class AssistantProfileBody(Body):
    owner_name: str = Field(default="", max_length=100)
    owner_role: str = Field(default="", max_length=300)
    address_owner_as: str = Field(default="", max_length=100)
    private_context: str = Field(default="", max_length=8000)
    assistant_name: str = Field(default="CNB Assistant", min_length=1, max_length=80)
    assistant_role: str = Field(default="Trợ lý điều hành cá nhân", min_length=1, max_length=2000)
    tone: Literal["professional", "friendly", "concise"] = "professional"
    private_instructions: str = Field(default="", max_length=5000)
    revision: int = Field(ge=0)


class OwnerDMBody(Body):
    enabled: bool
    confirm_private_access: bool = False
    expires_days: int = Field(default=30, ge=1, le=90)
    retention_days: int = Field(default=30, ge=1, le=365)
    revision: int = Field(ge=0)


class ReminderBody(Body):
    title: str = Field(min_length=1, max_length=500)
    project_id: str = Field(default="", max_length=128)
    remind_at: AwareDatetime
    timezone: str = Field(default="Asia/Ho_Chi_Minh", max_length=64)
    route: Literal["web", "zalo"] = "web"
    identity_id: str | None = Field(default=None, max_length=128)
    request_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class ProjectBriefBody(Body):
    project_ids: list[str] = Field(min_length=1, max_length=4)


class ReminderCancel(Body):
    revision: int = Field(ge=1)


class GroupQuestionBody(Body):
    conversation_id: str = Field(min_length=1, max_length=128)
    identity_id: str = Field(min_length=1, max_length=128)
    question: str = Field(min_length=1, max_length=600)
    wait_minutes: int = Field(default=1440, ge=15, le=1440)
    request_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    result_route: Literal["web", "zalo"] = "web"
    result_identity_id: str | None = Field(default=None, max_length=128)


class QuestionFollowupBody(Body):
    parent_revision: int = Field(ge=1)
    question: str = Field(min_length=1, max_length=600)
    wait_minutes: int = Field(default=60, ge=15, le=1440)
    request_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    result_route: Literal["web", "zalo"] = "web"
    result_identity_id: str | None = Field(default=None, max_length=128)


class DigestConfig(Body):
    title: str = Field(min_length=1, max_length=120)
    project_ids: list[str] = Field(min_length=1, max_length=4)
    timezone: str = Field(default="Asia/Ho_Chi_Minh", max_length=64)
    cadence: Literal["daily", "weekly"] = "daily"
    weekday: int = Field(default=0, ge=0, le=6)
    local_time: str = Field(default="17:30", max_length=5)
    report_kind: Literal["snapshot", "daily", "weekly", "monthly"] = "daily"
    previous: bool = False
    route: Literal["web", "zalo"] = "web"
    identity_id: str | None = Field(default=None, max_length=128)
    quiet_enabled: bool = True
    quiet_start: str = Field(default="22:00", max_length=5)
    quiet_end: str = Field(default="07:00", max_length=5)
    enabled: bool = False


class DigestCreate(DigestConfig):
    request_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class ResearchStart(Body):
    mode: Literal["search", "url"] = "search"
    query: str = Field(min_length=1, max_length=2000)
    confirm_public: bool = False
    request_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class ResearchRead(Body):
    url: str = Field(min_length=1, max_length=2000)
    confirm_public: bool = False


class ResearchConfirm(Body):
    mode: Literal["search", "url"]
    query: str = Field(min_length=1, max_length=2000)
    confirm_public: bool = False


class DigestUpdate(DigestConfig):
    revision: int = Field(ge=1)


class DigestToggle(Body):
    revision: int = Field(ge=1)
    enabled: bool
    review_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class DigestPreviewRun(Body):
    request_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


def routes(plugin: CnbPlugin) -> APIRouter:
    router = APIRouter()
    publications = Publications(plugin)
    questions = GroupQuestions(plugin)
    digests = Digests(plugin)
    research = PublicResearch(plugin)

    @router.get("/projects/{project_id}/research")
    async def research_list(project_id: str, request: Request, page: int = 0):
        if not 0 <= page <= 10000:
            raise HTTPException(422, "Trang nghiên cứu không hợp lệ.")
        return await guarded(research.history(actor(request, project_id), project_id, page))

    @router.post("/projects/{project_id}/research", status_code=201)
    async def research_start(project_id: str, body: ResearchStart, request: Request):
        return await guarded(research.start(actor(request, project_id), project_id, body.model_dump()))

    @router.get("/projects/{project_id}/research/{research_id}")
    async def research_detail(project_id: str, research_id: str, request: Request):
        return await guarded(research.detail(actor(request, project_id), project_id, research_id))

    @router.post("/projects/{project_id}/research/{research_id}/read")
    async def research_read(project_id: str, research_id: str, body: ResearchRead, request: Request):
        return await guarded(
            research.read(
                actor(request, project_id),
                project_id,
                research_id,
                body.url,
                confirm_public=body.confirm_public,
            )
        )

    @router.post("/projects/{project_id}/research/{research_id}/confirm")
    async def research_confirm(project_id: str, research_id: str, body: ResearchConfirm, request: Request):
        return await guarded(
            research.confirm(actor(request, project_id), project_id, research_id, body.model_dump())
        )

    @router.post("/projects/{project_id}/research/{research_id}/pages/{page_id}/save")
    async def research_save(project_id: str, research_id: str, page_id: str, request: Request):
        return await guarded(
            research.save_source(actor(request, project_id), project_id, research_id, page_id)
        )

    @router.delete("/projects/{project_id}/research/{research_id}")
    async def research_delete(project_id: str, research_id: str, request: Request):
        return await guarded(research.delete(actor(request, project_id), project_id, research_id))

    @router.get("/digests")
    async def digest_list(request: Request):
        return await guarded(digests.list(actor(request)))

    @router.post("/digests/preview")
    async def digest_preview(body: DigestConfig, request: Request):
        return await guarded(digests.preview(actor(request), body.model_dump()))

    @router.post("/digests", status_code=201)
    async def digest_create(body: DigestCreate, request: Request):
        return await guarded(digests.save(actor(request), body.model_dump()))

    @router.put("/digests/{schedule_id}")
    async def digest_update(schedule_id: str, body: DigestUpdate, request: Request):
        return await guarded(digests.save(actor(request), body.model_dump(), schedule_id))

    @router.patch("/digests/{schedule_id}/enabled")
    async def digest_toggle(schedule_id: str, body: DigestToggle, request: Request):
        return await guarded(
            digests.toggle(
                actor(request), schedule_id, body.revision, body.enabled, review_digest=body.review_digest
            )
        )

    @router.post("/digests/{schedule_id}/review")
    async def digest_review(schedule_id: str, body: PublicationVersion, request: Request):
        return await guarded(digests.review(actor(request), schedule_id, body.revision))

    @router.post("/digests/{schedule_id}/preview-run", status_code=201)
    async def digest_preview_run(schedule_id: str, body: DigestPreviewRun, request: Request):
        return await guarded(digests.enqueue_preview(actor(request), schedule_id, body.request_key))

    @router.get("/digests/runs")
    async def digest_history(request: Request, page: int = 0):
        return await guarded(digests.history(actor(request), page))

    @router.get("/digests/runs/{run_id}")
    async def digest_read(run_id: str, request: Request):
        return await guarded(digests.read_run(actor(request), run_id))

    @router.get("/group-questions/recipients")
    async def question_recipients(request: Request, conversation_id: str):
        return await guarded(questions.recipients(actor(request), conversation_id))

    @router.post("/group-questions/{question_id}/followup", status_code=201)
    async def question_followup(question_id: str, body: QuestionFollowupBody, request: Request):
        return await guarded(questions.followup(actor(request), question_id, body.model_dump()))

    @router.get("/group-questions")
    async def question_list(request: Request, page: int = 0):
        return await guarded(questions.list(actor(request), page))

    @router.post("/group-questions", status_code=201)
    async def question_create(body: GroupQuestionBody, request: Request):
        return await guarded(questions.create(actor(request), body.model_dump()))

    @router.get("/group-questions/{question_id}/result")
    async def question_result(question_id: str, request: Request):
        return await guarded(questions.result(actor(request), question_id))

    @router.post("/group-questions/{question_id}/cancel")
    async def question_cancel(question_id: str, body: ReminderCancel, request: Request):
        return await guarded(questions.cancel(actor(request), question_id, body.revision))

    @router.post("/group-questions/{question_id}/notification/cancel")
    async def question_notification_cancel(question_id: str, body: ReminderCancel, request: Request):
        return await guarded(QuestionResults(plugin).cancel(actor(request), question_id, body.revision))

    @router.get("/publications/targets")
    async def publication_targets(request: Request):
        return {"targets": await guarded(publications.targets(actor(request)))}

    @router.get("/publications")
    async def publication_list(request: Request, page: int = 0):
        return await guarded(publications.list(actor(request), page))

    @router.post("/publications", status_code=201)
    async def publication_create(body: PublicationBody, request: Request):
        return await guarded(publications.create(actor(request), body.model_dump()))

    @router.patch("/publications/{publication_id}")
    async def publication_edit(publication_id: str, body: PublicationEdit, request: Request):
        return await guarded(publications.edit(actor(request), publication_id, body.model_dump()))

    @router.post("/publications/{publication_id}/preview")
    async def publication_preview(publication_id: str, body: PublicationVersion, request: Request):
        return await guarded(publications.preview(actor(request), publication_id, body.revision))

    @router.post("/publications/{publication_id}/approve")
    async def publication_approve(publication_id: str, body: PublicationApproval, request: Request):
        return await guarded(publications.approve(actor(request), publication_id, body.model_dump()))

    @router.post("/publications/{publication_id}/cancel")
    async def publication_cancel(publication_id: str, body: PublicationVersion, request: Request):
        return await guarded(publications.cancel(actor(request), publication_id, body.revision))

    memory = MemoryService(plugin)
    work_service = WorkService(plugin)
    commitments = CommitmentService(plugin)
    people_service = PeopleService(plugin)
    connector_admin = ConnectorAdmin(plugin.ctx)
    intake = IntakeService(plugin)
    owner_chat = OwnerChat(plugin)
    report_service = ReportService(plugin)
    processing = ProcessingService(plugin)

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
        except (PluginError, ModelError):
            raise HTTPException(
                409,
                "Model chưa sẵn sàng. Kiểm tra cấu hình tại trang Model; không có tác vụ nào được xác nhận gửi ra ngoài.",
            ) from None
        except IntegrityError:
            raise HTTPException(409, "Liên kết không hợp lệ, đã bị xóa hoặc đã tồn tại.") from None
        except SQLAlchemyError:
            raise HTTPException(
                503, "Database tạm thời không sẵn sàng. Không xác nhận thao tác thành công."
            ) from None

    @router.get("/dashboard")
    async def dashboard(request: Request) -> dict[str, Any]:
        return await guarded(plugin.dashboard(actor(request)))

    @router.get("/reminders")
    async def reminders(request: Request, project_id: str = "", state: str = "", page: int = 0):
        if state not in {
            "",
            "pending",
            "web_ready",
            "provider_sent",
            "unknown",
            "blocked",
            "expired",
            "canceled",
        }:
            raise HTTPException(422, "Trạng thái nhắc không hợp lệ.")
        return await guarded(
            ReminderService(plugin).list(actor(request), project_id=project_id, status=state, page=page)
        )

    @router.post("/project-briefs")
    async def project_briefs(body: ProjectBriefBody, request: Request):
        return await guarded(ProjectBriefs(plugin).compare(actor(request), body.project_ids))

    @router.post("/reminders", status_code=201)
    async def create_reminder(body: ReminderBody, request: Request):
        return await guarded(ReminderService(plugin).create(actor(request), body.model_dump()))

    @router.post("/reminders/{reminder_id}/cancel")
    async def cancel_reminder(reminder_id: str, body: ReminderCancel, request: Request):
        return await guarded(ReminderService(plugin).cancel(actor(request), reminder_id, body.revision))

    @router.post("/reminders/{reminder_id}/acknowledge")
    async def acknowledge_reminder(reminder_id: str, body: ReminderCancel, request: Request):
        return await guarded(ReminderService(plugin).acknowledge(actor(request), reminder_id, body.revision))

    @router.get("/workspace-owner")
    async def workspace_owner(request: Request):
        return await guarded(people_service.workspace_owner(actor(request)))

    @router.get("/assistant-profile")
    async def assistant_profile(request: Request):
        return await guarded(AssistantProfile(plugin).get(actor(request)))

    @router.get("/owner-dm")
    async def owner_dm_policies(request: Request):
        return await guarded(OwnerAccess(plugin).policies(actor(request)))

    @router.get("/owner-dm/diagnostics")
    async def owner_dm_diagnostics(request: Request):
        return await guarded(OwnerDiagnostics(plugin).status(actor(request), connector=connector_admin))

    @router.put("/owner-dm/{identity_id}")
    async def owner_dm_policy(identity_id: str, body: OwnerDMBody, request: Request):
        return await guarded(OwnerAccess(plugin).configure(actor(request), identity_id, body.model_dump()))

    @router.put("/assistant-profile")
    async def save_assistant_profile(body: AssistantProfileBody, request: Request):
        return await guarded(AssistantProfile(plugin).save(actor(request), body.model_dump()))

    @router.get("/day")
    async def my_day(request: Request, project_id: str = "", page: int = 0):
        if not 0 <= page <= 10000:
            raise HTTPException(422, "Trang công việc không hợp lệ.")
        counts = await guarded(plugin.dashboard(actor(request), project_id))
        tasks = await plugin._all(
            """SELECT t.id,t.project_id,t.title,t.state,t.due_at,p.title project_title,p.timezone,x.name assignee_name
          FROM agent_rt.cnb_task t JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(t.tenant_id,t.agent,t.project_id)
          LEFT JOIN agent_rt.cnb_person x ON (x.tenant_id,x.agent,x.id)=(t.tenant_id,t.agent,t.assignee_id)
          WHERE t.tenant_id=:tenant AND t.agent=:agent AND p.status='active' AND (:project='' OR t.project_id=:project)
          AND t.state NOT IN ('completed','canceled') ORDER BY (t.state='reported_done') DESC,t.due_at NULLS LAST,t.created_at,t.id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "offset": page * 50},
        )
        return {"tasks": tasks[:50], "counts": counts, "has_more": len(tasks) > 50, "page": page}

    @router.get("/projects/{project_id}/chats")
    async def chat_sessions(project_id: str, request: Request):
        return await guarded(OwnerConversations(plugin).sessions(actor(request, project_id), project_id))

    @router.post("/projects/{project_id}/chats", status_code=201)
    async def create_chat_session(project_id: str, request: Request):
        return await guarded(OwnerConversations(plugin).create(actor(request, project_id), project_id))

    @router.get("/projects/{project_id}/chats/{session_id}")
    async def saved_chat(project_id: str, session_id: str, request: Request):
        return await guarded(
            OwnerConversations(plugin).turns(actor(request, project_id), project_id, session_id)
        )

    @router.post("/projects/{project_id}/chats/{session_id}/messages")
    async def saved_chat_message(project_id: str, session_id: str, body: SavedChatBody, request: Request):
        return await guarded(
            OwnerConversations(plugin).ask(
                actor(request, project_id),
                project_id,
                session_id,
                body.message,
                body.request_id,
                allow_actions=body.allow_actions,
            )
        )

    @router.get("/projects/{project_id}/conversation-messages")
    async def conversation_messages(
        project_id: str, request: Request, conversation_id: str = "", page: int = 0
    ):
        actor(request, project_id).require_owner()
        rows = await plugin._all(
            """SELECT e.id,e.conversation_id,c.title,e.sender_id,e.sender_name,e.body,e.origin,e.received_at,e.source_at,
          p.name person_name,i.is_owner,r.status reply_status
          FROM agent_rt.cnb_event e JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
          LEFT JOIN agent_rt.cnb_identity i ON i.tenant_id=e.tenant_id AND i.agent=e.agent AND i.provider='zalo' AND i.account=substr(c.channel,6) AND i.external_id=e.sender_id
          LEFT JOIN agent_rt.cnb_person p ON (p.tenant_id,p.agent,p.id)=(i.tenant_id,i.agent,i.person_id)
          LEFT JOIN agent_rt.cnb_group_reply r ON (r.tenant_id,r.agent,r.event_id)=(e.tenant_id,e.agent,e.id)
          WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.project_id=:project AND (:conversation='' OR e.conversation_id=:conversation)
          ORDER BY e.received_at DESC,e.id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "conversation": conversation_id, "offset": max(0, page) * 50},
        )
        return {"messages": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    @router.get("/identity-candidates")
    async def identity_candidates(request: Request, account_id: str):
        actor(request).require_owner()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id):
            raise HTTPException(422, "Account không hợp lệ.")
        rows = await plugin._all(
            """SELECT e.sender_id external_id,max(e.sender_name) display_name,count(*) message_count
          FROM agent_rt.cnb_event e JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
          WHERE e.tenant_id=:tenant AND e.agent=:agent AND c.channel=:channel AND e.sender_id<>'' AND e.origin='inbound'
          GROUP BY e.sender_id ORDER BY max(e.received_at) DESC LIMIT 100""",
            {"channel": "zalo-" + account_id},
        )
        return {"people": rows}

    @router.get("/connector/accounts/{account_id}/friends")
    async def account_friends(account_id: str, request: Request):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id):
            raise HTTPException(422, "Account không hợp lệ.")
        result = await guarded(
            connector_admin.call(actor(request), "GET", "/friends/" + account_id + "/list")
        )
        return {
            "people": [
                {"external_id": p["user_id"], "display_name": p.get("display_name", "")}
                for p in result[:1000]
            ]
        }

    @router.patch("/processing/settings")
    async def processing_settings(body: ProcessingBody, request: Request):
        return await guarded(processing.set_paused(actor(request), body.revision, body.paused))

    @router.get("/projects/{project_id}/activity")
    async def activity(project_id: str, request: Request, state: str = "", page: int = 0):
        return await guarded(processing.activity(actor(request, project_id), project_id, state, page))

    @router.get("/projects/{project_id}/events/{event_id}")
    async def event_evidence(project_id: str, event_id: str, request: Request):
        return await guarded(processing.event(actor(request, project_id), project_id, event_id))

    @router.post("/projects/{project_id}/events/{event_id}/retry")
    async def retry_event(project_id: str, event_id: str, body: RetryEventBody, request: Request):
        return await guarded(
            processing.retry(actor(request, project_id), project_id, event_id, body.revision, body.reason)
        )

    @router.post("/ingress/process")
    async def process_ingress(request: Request, project_id: str | None = None):
        actor(request).require_owner()
        return await guarded(intake.run_batch(project_id=project_id))

    @router.get("/projects/{project_id}/requests")
    async def project_requests(project_id: str, request: Request, page: int = 0):
        return await guarded(intake.requests(actor(request, project_id), project_id, page))

    @router.patch("/projects/{project_id}/requests/{request_id}")
    async def decide_request(project_id: str, request_id: str, body: RequestChange, request: Request):
        return await guarded(
            intake.decide(
                actor(request, project_id), project_id, request_id, body.revision, body.state, body.reason
            )
        )

    @router.post("/projects/{project_id}/chat")
    async def chat(project_id: str, body: ChatBody, request: Request):
        return await guarded(
            owner_chat.chat(
                actor(request, project_id), project_id, body.message, allow_actions=body.allow_actions
            )
        )

    @router.post("/projects/{project_id}/reports", status_code=201)
    async def make_report(project_id: str, body: ReportBody, request: Request):
        return await guarded(
            report_service.generate(actor(request, project_id), project_id, **body.model_dump())
        )

    @router.get("/projects/{project_id}/reports")
    async def reports(project_id: str, request: Request, page: int = 0):
        return await guarded(report_service.list(actor(request, project_id), project_id, page))

    @router.get("/projects/{project_id}/reports/{report_id}")
    async def report(project_id: str, report_id: str, request: Request, revision: int | None = None):
        return await guarded(report_service.read(actor(request, project_id), project_id, report_id, revision))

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

    @router.get("/projects/{project_id}/sources")
    async def list_sources(project_id: str, request: Request, q: str = "", page: int = 0):
        return await guarded(memory.sources(actor(request, project_id), project_id, q=q, page=page))

    @router.get("/projects/{project_id}/document-search")
    async def document_search(project_id: str, request: Request, q: str = ""):
        return await guarded(DocumentService(plugin).search(actor(request, project_id), project_id, q))

    @router.get("/projects/{project_id}/sources/{source_id}")
    async def source_preview(project_id: str, source_id: str, request: Request, page: int = 0):
        return await guarded(
            memory.evidence_preview(actor(request, project_id), project_id, source_id, page=page)
        )

    @router.delete("/projects/{project_id}/sources/{source_id}")
    async def delete_source(project_id: str, source_id: str, request: Request, revision: int):
        return await guarded(
            memory.delete_source(actor(request, project_id), project_id, source_id, revision)
        )

    @router.get("/projects/{project_id}/facts")
    async def facts(
        project_id: str, request: Request, q: str = "", state: str = "", page: int = 0, source_id: str = ""
    ):
        return await guarded(
            memory.facts(
                actor(request, project_id), project_id, q=q, status=state, page=page, source_id=source_id
            )
        )

    @router.post("/projects/{project_id}/facts", status_code=201)
    async def propose_fact(project_id: str, body: FactBody, request: Request):
        return await guarded(memory.propose_fact(actor(request, project_id), project_id, body.model_dump()))

    @router.post("/projects/{project_id}/facts/batch-review")
    async def review_fact_batch(project_id: str, body: FactBatchReview, request: Request):
        return await guarded(
            memory.review_batch(
                actor(request, project_id),
                project_id,
                [item.model_dump() for item in body.items],
                body.status,
                body.reason,
            )
        )

    @router.patch("/projects/{project_id}/facts/{fact_id}")
    async def review_fact(project_id: str, fact_id: str, body: FactReview, request: Request):
        return await guarded(
            memory.review_fact(actor(request, project_id), project_id, fact_id, body.model_dump())
        )

    @router.get("/projects/{project_id}/facts/{fact_id}/history")
    async def fact_history(project_id: str, fact_id: str, request: Request):
        return {"revisions": await guarded(memory.history(actor(request, project_id), project_id, fact_id))}

    @router.get("/people")
    async def people(request: Request, q: str = "", page: int = 0):
        return await guarded(people_service.people(actor(request), q, page))

    @router.post("/people", status_code=201)
    async def create_person(body: PersonBody, request: Request):
        return await guarded(people_service.create(actor(request), body.name, body.aliases, body.role_label))

    @router.get("/identities")
    async def identities(request: Request, page: int = 0):
        return await guarded(people_service.identities(actor(request), page))

    @router.post("/identities", status_code=201)
    async def confirm_identity(body: IdentityBody, request: Request):
        return await guarded(people_service.confirm(actor(request), body.model_dump()))

    @router.delete("/identities/{identity_id}")
    async def revoke_identity(identity_id: str, request: Request, revision: int):
        return await guarded(people_service.revoke(actor(request), identity_id, revision))

    @router.post("/projects/{project_id}/tasks", status_code=201)
    async def create_task(project_id: str, body: TaskBody, request: Request):
        return await guarded(
            work_service.create_task(actor(request, project_id), project_id, body.model_dump())
        )

    @router.get("/projects/{project_id}/commitments")
    async def list_commitments(
        project_id: str, request: Request, state: str = "", q: str = "", page: int = 0
    ):
        return await guarded(
            commitments.list(actor(request, project_id), project_id, status=state, q=q, page=page)
        )

    @router.post("/projects/{project_id}/commitments", status_code=201)
    async def record_commitment(project_id: str, body: CommitmentBody, request: Request):
        return await guarded(commitments.create(actor(request, project_id), project_id, body.model_dump()))

    @router.patch("/projects/{project_id}/commitments/{commitment_id}")
    async def change_commitment(
        project_id: str, commitment_id: str, body: CommitmentChange, request: Request
    ):
        return await guarded(
            commitments.change(actor(request, project_id), project_id, commitment_id, body.model_dump())
        )

    @router.get("/projects/{project_id}/commitments/{commitment_id}/history")
    async def commitment_history(project_id: str, commitment_id: str, request: Request):
        return await guarded(commitments.history(actor(request, project_id), project_id, commitment_id))

    @router.patch("/projects/{project_id}/tasks/{task_id}")
    async def change_task(project_id: str, task_id: str, body: TaskChange, request: Request):
        return await guarded(
            work_service.change_task(actor(request, project_id), project_id, task_id, body.model_dump())
        )

    @router.get("/projects/{project_id}/tasks/{task_id}/timeline")
    async def task_timeline(project_id: str, task_id: str, request: Request):
        return {
            "changes": await guarded(work_service.timeline(actor(request, project_id), project_id, task_id))
        }

    @router.get("/conversations")
    async def conversations(request: Request) -> dict[str, Any]:
        return {"conversations": await guarded(plugin.conversations(actor(request)))}

    @router.post("/conversations", status_code=status.HTTP_201_CREATED)
    async def create_conversation(body: ConversationBody, request: Request) -> dict[str, Any]:
        return await guarded(plugin.create_conversation(actor(request, body.project_id), body.model_dump()))

    @router.patch("/conversations/{conversation_id}")
    async def update_conversation(conversation_id: str, body: ConversationChange, request: Request):
        return await guarded(plugin.update_conversation(actor(request), conversation_id, body.model_dump()))

    @router.get("/inbox")
    async def inbox(
        request: Request, state: str = "open", project_id: str | None = None, kind: str = "", page: int = 0
    ) -> dict[str, Any]:
        if state not in {"open", "resolved", "dismissed"}:
            raise HTTPException(422, "state không hợp lệ.")
        if kind not in {"", "request", "task", "fact", "event"}:
            raise HTTPException(422, "Loại mục cần duyệt không hợp lệ.")
        page = max(0, page)
        rows = await guarded(
            plugin.inbox(actor(request, project_id), state, project_id, kind=kind, limit=51, offset=page * 50)
        )
        return {"items": rows[:50], "has_more": len(rows) > 50, "page": page}

    @router.get("/projects/{project_id}/inbox/{item_id}")
    async def inbox_detail(project_id: str, item_id: str, request: Request):
        return await guarded(InboxReview(plugin).detail(actor(request, project_id), project_id, item_id))

    @router.patch("/projects/{project_id}/inbox/{item_id}")
    async def resolve_inbox(project_id: str, item_id: str, body: InboxChange, request: Request):
        return await guarded(
            plugin.resolve_inbox(actor(request, project_id), project_id, item_id, body.model_dump())
        )

    @router.get("/tasks")
    async def tasks(
        request: Request,
        state: str = "",
        project_id: str | None = None,
        q: str = "",
        page: int = 0,
        task_id: str = "",
    ) -> dict[str, Any]:
        page = max(0, page)
        rows = await guarded(
            plugin.tasks(
                actor(request, project_id),
                state,
                project_id,
                q=q,
                limit=51,
                offset=page * 50,
                task_id=task_id,
            )
        )
        return {
            "tasks": [
                {**row, "allowed_transitions": sorted(TRANSITIONS.get(row["state"], set()))}
                for row in rows[:50]
            ],
            "page": page,
            "has_more": len(rows) > 50,
        }

    @router.get("/connector/accounts")
    async def connector_accounts(request: Request):
        return {"accounts": await guarded(connector_admin.call(actor(request), "GET", "/accounts"))}

    @router.post("/connector/accounts", status_code=201)
    async def connector_create(body: ConnectorAccountBody, request: Request):
        return await guarded(
            connector_admin.call(
                actor(request), "POST", "/accounts", {**body.model_dump(), "channel": "zalo_personal"}
            )
        )

    @router.patch("/connector/accounts/{account_id}/listen")
    async def connector_listen(account_id: str, body: Body, request: Request):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id):
            raise HTTPException(422, "account_id không hợp lệ.")
        policy = await guarded(plugin.connector_listen_policy(actor(request), account_id))
        return await guarded(
            connector_admin.call(
                actor(request),
                "PATCH",
                "/accounts/" + account_id,
                policy,
            )
        )

    @router.patch("/connector/accounts/{account_id}")
    async def connector_account_change(account_id: str, body: ConnectorAccountChange, request: Request):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id):
            raise HTTPException(422, "account_id không hợp lệ.")
        return await guarded(
            connector_admin.call(actor(request), "PATCH", "/accounts/" + account_id, body.model_dump())
        )

    @router.get("/connector/bridge")
    async def connector_bridge(request: Request):
        return await guarded(connector_admin.call(actor(request), "GET", "/bridge"))

    @router.get("/connector/accounts/{account_id}/groups")
    async def connector_groups(account_id: str, request: Request, offset: int = 0):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id) or not 0 <= offset <= 10000:
            raise HTTPException(422, "Account/offset không hợp lệ.")
        return await guarded(
            connector_admin.call(actor(request), "GET", f"/accounts/{account_id}/groups?offset={offset}")
        )

    @router.get("/connector/replies")
    async def connector_reply_activity(request: Request):
        actor(request).require_owner()
        return {
            "replies": await plugin._all(
                """SELECT c.title,r.status,r.created_at,r.finished_at
          FROM agent_rt.cnb_group_reply r JOIN agent_rt.cnb_event e ON (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
          JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
          WHERE r.tenant_id=:tenant AND r.agent=:agent ORDER BY r.created_at DESC LIMIT 20""",
                {},
            )
        }

    @router.get("/connector/accounts/{account_id}/groups/{thread_id}/members")
    async def connector_group_members(account_id: str, thread_id: str, request: Request, offset: int = 0):
        if (
            not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id)
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", thread_id)
            or not 0 <= offset <= 10000
        ):
            raise HTTPException(422, "Account/group không hợp lệ.")
        return await guarded(
            connector_admin.call(
                actor(request), "GET", f"/accounts/{account_id}/groups/{thread_id}/members?offset={offset}"
            )
        )

    @router.put("/connector/accounts/{account_id}/groups/{thread_id}")
    async def connector_group_policy(
        account_id: str, thread_id: str, body: GroupPolicyBody, request: Request
    ):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id) or not re.fullmatch(
            r"[A-Za-z0-9_.-]{1,100}", thread_id
        ):
            raise HTTPException(422, "Account/group không hợp lệ.")
        service = GroupChannels(plugin)
        result = await guarded(service.configure(actor(request), account_id, thread_id, body.model_dump()))
        try:
            await service.sync(actor(request), account_id)
        except CnbError:
            return {
                **result,
                "synced": False,
                "detail": "Đã lưu quyền tại CNB; chưa đồng bộ được Zalo. Bấm Đồng bộ lại.",
            }
        return {**result, "synced": True}

    @router.post("/connector/accounts/{account_id}/qr")
    async def connector_qr_start(account_id: str, request: Request):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id):
            raise HTTPException(422, "account_id không hợp lệ.")
        return await guarded(
            connector_admin.call(actor(request), "POST", "/accounts/" + account_id + "/login")
        )

    @router.get("/connector/accounts/{account_id}/qr")
    async def connector_qr_status(account_id: str, request: Request):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}", account_id):
            raise HTTPException(422, "account_id không hợp lệ.")
        return await guarded(
            connector_admin.call(actor(request), "GET", "/accounts/" + account_id + "/login/status")
        )

    return router
