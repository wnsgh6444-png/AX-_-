"""Data contracts for two intentionally isolated manufacturing domains."""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field, field_validator

Domain = Literal['lubricants', 'battery']

class TroubleInput(BaseModel):
    domain: Domain
    equipment: str = Field(default='', max_length=200)
    configuration: str = Field(default='', max_length=400)
    process: str = Field(default='', max_length=200)
    alarm: str = Field(default='', max_length=200)
    symptom: str = Field(default='', max_length=2000)
    conditions: str = Field(default='', max_length=2000)
    quality: str = Field(default='', max_length=1000)
    observations: str = Field(default='', max_length=2000)
    feedback: str = Field(default='', max_length=2000)
    product_grade: str = Field(default='', max_length=160)
    lot_id: str = Field(default='', max_length=160)
    context_tags: list[str] = Field(default_factory=list, max_length=20)
    measurements: dict[str, float] = Field(default_factory=dict, max_length=30)

    @field_validator('equipment','configuration','process','alarm','symptom','conditions','quality',
                     'observations','feedback','product_grade','lot_id')
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator('context_tags')
    @classmethod
    def normalize_tags(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(x.strip().lower() for x in value if x.strip()))

class SourceRecord(BaseModel):
    id: str = Field(min_length=1)
    domain: Domain
    document_type: Literal['TROUBLE','MANUAL']
    verification: Literal['synthetic','approved','unverified'] = 'unverified'
    title: str
    source: str
    revision: str = ''
    equipment: str
    configuration: str = ''
    process: str
    alarm: str = ''
    symptom: str
    conditions: str = ''
    quality: str = ''
    observations: str = ''
    product_grade: str = ''
    context_tags: list[str] = Field(default_factory=list)
    measurements: dict[str, float] = Field(default_factory=dict)
    cause_id: str
    cause: str
    evidence: list[str] = Field(default_factory=list)
    checks: list[str] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)
    safety: list[str] = Field(default_factory=list)
    risk_level: Literal['normal','high'] = 'normal'

    @field_validator('evidence','checks','actions','safety')
    @classmethod
    def no_empty_items(cls, value: list[str]) -> list[str]:
        return [x.strip() for x in value if isinstance(x,str) and x.strip()]

class Citation(BaseModel):
    source_id: str
    title: str
    source: str
    verification: str
    retrieval_score: float
    similarity_explanation: list[str]

class CauseCandidate(BaseModel):
    rank: int
    cause_id: str
    cause: str
    score: float  # heuristic relative relevance; NOT a calibrated probability
    basis: list[str]
    checks: list[str]
    actions: list[str]
    safety: list[str]
    citations: list[Citation]
    risk_level: str = 'normal'

class AgentResult(BaseModel):
    domain: Domain
    status: Literal['NEEDS_INPUT','NEEDS_EVIDENCE','PROVISIONAL','READY']
    mode: str
    warnings: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    candidates: list[CauseCandidate] = Field(default_factory=list)
    retrieved_sources: list[Citation] = Field(default_factory=list)
    elapsed_seconds: float
    safety_notice: str = 'AI 결과는 설비 진단 확정이나 작업 허가가 아닙니다. 승인된 SOP, 안전 절차, 현장 담당자 확인이 필요합니다.'

class EvaluationCase(BaseModel):
    case_id: str
    input: TroubleInput
    true_cause_id: str
    category: str = '일반'
    difficulty: str = '보통'

class HumanRecord(BaseModel):
    case_id: str
    manual_seconds: float = Field(gt=0)
    ai_assisted_total_seconds: float | None = Field(default=None, gt=0)
    manual_rank1: str = ''
    manual_rank2: str = ''
    manual_rank3: str = ''
    evidence_score: float | None = Field(default=None, ge=1, le=5)
    inspection_score: float | None = Field(default=None, ge=1, le=5)
    action_score: float | None = Field(default=None, ge=1, le=5)

class ExpertReview(BaseModel):
    case_id: str
    method: Literal['manual','baseline','hybrid','semantic_hybrid']
    reviewer_id: str
    evidence_score: int = Field(ge=1, le=5)
    inspection_score: int = Field(ge=1, le=5)
    action_score: int = Field(ge=1, le=5)
    comments: str = Field(default='', max_length=1000)
