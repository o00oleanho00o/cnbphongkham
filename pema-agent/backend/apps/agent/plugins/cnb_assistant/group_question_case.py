"""A bounded CodeNode-only case; all public text still needs one-off owner review."""

from datetime import datetime, timedelta
from typing import Awaitable, Callable

from pydantic import BaseModel, ConfigDict, Field

from agentcore.cases import Budget, CaseSpec, CodeNode, Decision, Edge, Graph, StopRules, Trigger

KIND = "cnb_group_question"


class QuestionCaseState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: str = Field(min_length=1, max_length=128)
    owner_subject: str = Field(min_length=1, max_length=300)
    polls: int = 0
    failures: int = 0


def question_case(advance: Callable[[QuestionCaseState, datetime], Awaitable[Decision]]) -> CaseSpec:
    return CaseSpec(
        kind=KIND,
        state_model=QuestionCaseState,
        goal=lambda _: (
            "Thu một phản hồi đúng người/nhóm cho câu hỏi đã duyệt, rồi lưu kết quả riêng cho chủ."
        ),
        verify=lambda _: (
            "Câu hỏi đã duyệt, kết quả provider, UID người trả lời và sự kiện gốc trong Theo dõi trao đổi."
        ),
        triggers=(Trigger("clock"), Trigger("event", "cnb_question_changed")),
        graph=Graph(
            start="check",
            nodes=(CodeNode("check", advance),),
            edges=(
                Edge("check", "check", counter="polls"),
                Edge("check", "check", counter="failures", on="error"),
            ),
        ),
        stop=StopRules(
            max_turns=1, max_proactive=0, max_age=timedelta(days=2), counters={"polls": 3000, "failures": 3}
        ),
        budget=Budget(per_person_per_day=2),
    )


def correlation(code: str) -> str:
    return f"[Q:{code.upper()}]"


def notice(code: str) -> str:
    return f"Để phản hồi, bắt đầu tin nhắn bằng {correlation(code)} rồi một dấu cách và nội dung; phản hồi được chuyển riêng cho chủ tài khoản."


def published_question(name: str, question: str, code: str) -> str:
    return f"Nhờ {name[:80]} cho biết: {question.strip()}\n{notice(code)}"


def matching_reply(body: str, code: str) -> bool:
    prefix = correlation(code).casefold() + " "
    return body.lstrip().casefold().startswith(prefix) and bool(body.lstrip()[len(prefix) :].strip())
