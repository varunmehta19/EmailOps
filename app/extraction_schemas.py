"""Pydantic schemas for structured email task extraction."""

from dataclasses import dataclass
from datetime import date, time
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    PrivateAttr,
    StringConstraints,
    model_validator,
)


NonEmptyText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]

DatabaseText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=255,
    ),
]

Priority = Literal["high", "normal", "low"]


@dataclass(frozen=True, slots=True)
class TaskAssessment:
    """Locally derived metadata outside the provider's response contract."""

    deadline_alternatives: tuple[date, ...] = ()
    deadline_range_start: date | None = None
    due_time: time | None = None
    deadline_unclear: bool = False
    explicit_urgency: bool = False
    explicit_non_urgency: bool = False
    review_reasons: tuple[str, ...] = ()
    action_grounded: bool = False
    action_location_ambiguous: bool = False
    shared_owners: tuple[str, ...] = ()
    owner_address: str | None = None
    explicit_assignment: bool = False


class TaskEvidence(BaseModel):
    """Supporting source evidence for an extracted task."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    task: NonEmptyText
    owner: NonEmptyText | None
    deadline: NonEmptyText | None
    priority: NonEmptyText | None


class ExtractedTask(BaseModel):
    """Represent one actionable task extracted from an email."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    title: DatabaseText
    owner: DatabaseText | None
    due_date: date | None
    priority: Priority
    evidence: TaskEvidence
    requires_review: bool
    _assessment: TaskAssessment = PrivateAttr(default_factory=TaskAssessment)

    @property
    def assessment(self) -> TaskAssessment:
        """Return the metadata derived by local validation."""
        return self._assessment

    def with_assessment(self, assessment: TaskAssessment) -> "ExtractedTask":
        task = self.model_copy()
        task._assessment = assessment
        return task

    @model_validator(mode="after")
    def validate_evidence(self) -> "ExtractedTask":
        """Require evidence for populated task attributes."""

        if self.owner is not None and self.evidence.owner is None:
            raise ValueError("Owner requires supporting evidence.")

        if (
            self.due_date is not None
            and self.evidence.deadline is None
        ):
            raise ValueError("Due date requires supporting evidence.")

        if (
            self.priority != "normal"
            and self.evidence.priority is None
        ):
            raise ValueError(
                "Non-normal priority requires supporting evidence."
            )

        return self


class TaskExtractionResult(BaseModel):
    """Represent the complete task extraction response."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    tasks: list[ExtractedTask]
