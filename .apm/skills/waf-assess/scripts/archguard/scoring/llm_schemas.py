"""Pydantic response schemas for Gemini structured output.

Pydantic is used only here because google-genai turns these models into a
response schema and parses the JSON reply into them. The rest of the
codebase uses frozen dataclasses.
"""

from typing import List, Literal

from pydantic import BaseModel, Field


class EvidenceOut(BaseModel):
    quote: str = Field(description="Verbatim sentence or phrase copied from the document.")
    section_id: str = Field(description="ID of the document section the quote comes from.")


class RecommendationOut(BaseModel):
    title: str = Field(description="Short imperative title of the improvement.")
    detail: str = Field(description="What to change in the architecture and why, citing the framework.")
    priority: Literal["high", "medium", "low"]


class CriterionAssessmentOut(BaseModel):
    criterion_id: str = Field(description="ID of the criterion being assessed, exactly as given.")
    level: int = Field(description="Rubric level, an integer from the rubric.")
    rationale: str = Field(description="Two to four sentences explaining the level.")
    evidence: List[EvidenceOut] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list, description="Missing or risky aspects.")
    recommendations: List[RecommendationOut] = Field(default_factory=list)


class BatchAssessmentOut(BaseModel):
    assessments: List[CriterionAssessmentOut]


class ChecklistFindingOut(BaseModel):
    item_id: str = Field(description="ID of the checklist item, exactly as shown in square brackets.")
    level: int = Field(description="Rubric level, 1 or higher.")
    quote: str = Field(description="Verbatim sentence or phrase copied from the document that addresses the item.")
    section_id: str = Field(description="ID of the document section the quote comes from.")


class ChecklistOut(BaseModel):
    findings: List[ChecklistFindingOut] = Field(
        default_factory=list, description="Only the checklist items the document addresses."
    )


class ScopeDecisionOut(BaseModel):
    in_scope: bool = Field(description="True if the message is within the assistant's scope.")
    reason: str = Field(description="One short sentence explaining the decision.")


class ImprovementPlanOut(BaseModel):
    summary: str = Field(description="One paragraph summarising the overall alignment.")
    steps: List[str] = Field(description="Ordered, prioritised improvement steps.")


__all__ = [
    "BatchAssessmentOut",
    "ChecklistFindingOut",
    "ChecklistOut",
    "CriterionAssessmentOut",
    "EvidenceOut",
    "ImprovementPlanOut",
    "RecommendationOut",
    "ScopeDecisionOut",
]
