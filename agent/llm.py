"""Optional LLM ranking. Only approved candidate IDs are accepted as output.

The LLM cannot write maintenance instructions or citations into displayed results.
It may only prioritize pre-retrieved evidence and request additional context.
"""
from __future__ import annotations
import json
import os
from typing import Any
from pathlib import Path
from .models import TroubleInput, CauseCandidate


def load_system_prompt() -> str:
    """Read the workshop's editable fixed System Prompt on every call."""
    return (Path(__file__).resolve().parents[1] / 'SYSTEM_PROMPT.md').read_text(encoding='utf-8')



def rerank_with_llm(q: TroubleInput, candidates: list[CauseCandidate], model: str | None = None) -> tuple[list[str], list[str]]:
    if not os.getenv('OPENAI_API_KEY'):
        raise RuntimeError('OPENAI_API_KEY 환경변수가 설정되지 않았습니다.')
    from openai import OpenAI
    client = OpenAI(timeout=25.0, max_retries=1)
    payload: dict[str, Any] = {
        'input': q.model_dump(),
        'allowed_candidates': [
            {'cause_id': c.cause_id, 'cause': c.cause, 'score': c.score,
             'sources': [{'source_id': ci.source_id, 'title': ci.title} for ci in c.citations],
             'basis': c.basis}
            for c in candidates
        ],
    }
    result = client.responses.create(
        model=model or os.getenv('OPENAI_MODEL', 'gpt-4.1-mini'),
        instructions=load_system_prompt(),
        input=json.dumps(payload, ensure_ascii=False),
        store=False,
    )
    raw = result.output_text.strip()
    # JSON wrapper recovery is for interoperability; invalid candidates still rejected.
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError('LLM 응답이 JSON 객체가 아닙니다.')
    valid = {c.cause_id for c in candidates}
    proposed = parsed.get('ranked_cause_ids', [])
    if not isinstance(proposed, list):
        raise ValueError('순위 목록 형식 오류')
    ordered = []
    for item in proposed:
        if not isinstance(item, str) or item not in valid or item in ordered:
            continue
        ordered.append(item)
        if len(ordered) == 3:
            break
    if not ordered:
        raise ValueError('검증 가능한 원인 ID가 없습니다.')
    questions = parsed.get('additional_questions', [])
    if not isinstance(questions, list):
        questions = []
    questions = [s[:160] for s in questions if isinstance(s, str) and s.strip()][:3]
    return ordered, questions
