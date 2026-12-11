"""Server-created context and conservative work transitions. Content never grants rights."""

from dataclasses import dataclass
from typing import Literal


class CnbError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True, slots=True)
class ActorContext:
    subject: str
    role: Literal["owner", "observer", "customer"]
    project_id: str | None = None
    audience: str = "private"

    def require_owner(self) -> None:
        if self.role != "owner" or self.audience != "private":
            raise CnbError(403, "Chỉ owner trong không gian riêng được thực hiện thao tác này.")


TRANSITIONS = {
    "open": {"in_progress", "waiting", "deferred", "reported_done", "canceled"},
    "in_progress": {"waiting", "deferred", "reported_done", "canceled"},
    "waiting": {"in_progress", "deferred", "reported_done", "canceled"},
    "deferred": {"open", "in_progress", "canceled"},
    "reported_done": {"completed", "in_progress", "canceled"},
    "completed": {"open"},
    "canceled": {"open"},
}


def transition_task(current: str, target: str, actor: ActorContext, reason: str) -> None:
    actor.require_owner()
    if target not in TRANSITIONS.get(current, set()):
        raise CnbError(409, "Chuyển trạng thái không hợp lệ; báo xong cần owner xác nhận.")
    if not reason.strip():
        raise CnbError(422, "Cần lý do hoặc bằng chứng cho thay đổi trạng thái.")
