"""Human-in-the-loop evidence-first Agent: validate -> retrieve -> cite -> rank -> review."""
from __future__ import annotations
import json
import time
from collections import defaultdict
from pathlib import Path
from .models import AgentResult,CauseCandidate,Citation,SourceRecord,TroubleInput
from .retrieval import Retriever,Hit
from .llm import rerank_with_llm

ROOT=Path(__file__).resolve().parents[1]
DATA_PATH=ROOT/'data'/'knowledge.json'
SAFETY_NOTE='이 결과는 진단 확정이나 작업 지시가 아닙니다. 승인된 현장 SOP·설비 매뉴얼과 자격 있는 담당자의 검토 및 작업 허가가 우선입니다.'


def load_knowledge(path: Path=DATA_PATH) -> list[SourceRecord]:
    raw=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(raw,list):
        raise ValueError('지식 데이터는 JSON 배열이어야 합니다.')
    items=[SourceRecord.model_validate(x) for x in raw]
    if len({r.id for r in items})!=len(items):
        raise ValueError('중복된 문서 ID')
    for r in items:
        if not r.cause_id.startswith('LUB-' if r.domain=='lubricants' else 'BAT-'):
            raise ValueError(f'도메인 원인 ID 불일치: {r.id}')
    return items


def questions_for(q: TroubleInput) -> list[str]:
    result=[]
    if not q.equipment: result.append('설비명/설비 ID와 구성품을 확인해 주세요.')
    if not(q.symptom or q.observations or q.alarm): result.append('이상 현상, 관찰사항 또는 Alarm 코드를 입력해 주세요.')
    if not q.conditions: result.append('문제 발생 시의 부하, 온도, 기동 여부 등 운전 조건을 알려 주세요.')
    if not q.alarm: result.append('Alarm 코드가 있었나요? 없다면 없음이라고 확인해 주세요.')
    if not q.context_tags: result.append('현재 공정의 운전 Context 태그를 선택하면 유사 사례를 더 잘 구분할 수 있습니다.')
    if q.domain=='lubricants' and not q.product_grade:
        result.append('윤활유 제품 종류/점도 등급을 알려 주세요(선택).')
    if q.domain=='battery' and not q.process:
        result.append('이차전지 공정 단계(코팅·건조·압연·용접·화성 등)를 알려 주세요.')
    return result


def citation(h: Hit) -> Citation:
    r=h.record
    return Citation(source_id=r.id,title=r.title,source=r.source,
                    verification=r.verification,retrieval_score=round(h.score,3),
                    similarity_explanation=h.reasons)


def unique(items: list[str],limit: int=8) -> list[str]:
    return list(dict.fromkeys(x for x in items if x))[:limit]


def rank_causes_from_hits(hits: list[Hit], limit: int=3) -> list[CauseCandidate]:
    """Rank from a frozen retrieval snapshot; never re-search or inspect gold labels."""
    groups:dict[str,list[Hit]]=defaultdict(list)
    for hit in hits: groups[hit.record.cause_id].append(hit)
    candidates=[]
    for cid,group in groups.items():
        group.sort(key=lambda h:-h.score)
        main=group[0]
        score=min(1.0,main.score + min(.04,(len(group)-1)*.015))
        candidates.append(CauseCandidate(
            rank=0,cause_id=cid,cause=main.record.cause,score=round(score,3),
            basis=unique([x for h in group[:3] for x in h.record.evidence],5),
            checks=unique([x for h in group[:3] for x in h.record.checks],5),
            actions=unique([x for h in group[:3] for x in h.record.actions],4),
            safety=unique([x for h in group[:3] for x in h.record.safety],4),
            citations=[citation(h) for h in group[:3]],
            risk_level='high' if any(h.record.risk_level=='high' for h in group) else 'normal'))
    candidates.sort(key=lambda c:(-c.score,c.cause_id))
    chosen=candidates[:limit]
    for idx,c in enumerate(chosen,1): c.rank=idx
    return chosen

class TroubleshootingAgent:
    def __init__(self,records: list[SourceRecord]|None=None):
        self.records=records if records is not None else load_knowledge()
        self.retriever=Retriever(self.records)

    def analyze(self,q: TroubleInput,retrieval_mode: str='hybrid',use_llm: bool=False)->AgentResult:
        start=time.perf_counter()
        questions=questions_for(q)
        if not (q.symptom or q.observations or q.alarm):
            return AgentResult(domain=q.domain,status='NEEDS_INPUT',mode='입력 확인',questions=questions,
                warnings=['이상 현상·관찰 사항·Alarm 중 최소 하나를 입력해야 합니다.'],
                elapsed_seconds=round(time.perf_counter()-start,4))
        hits=self.retriever.search(q,mode=retrieval_mode,k=16)
        if not hits:
            return AgentResult(domain=q.domain,status='NEEDS_EVIDENCE',mode='근거 검색',questions=questions,
                warnings=['선택한 사업 도메인에서 기준을 충족하는 관련 문서를 찾지 못했습니다. 원인을 추정하지 않습니다.'],
                elapsed_seconds=round(time.perf_counter()-start,4))
        chosen=rank_causes_from_hits(hits,limit=3)
        candidates=rank_causes_from_hits(hits,limit=6)
        warnings=[]
        mode_label={'baseline':'증상 TF-IDF 검색(비교 기준선)',
                    'hybrid':'로컬 RAG + Context 기반 Hybrid 재순위화',
                    'semantic_hybrid':'로컬 임베딩 + Context Hybrid RAG'}[retrieval_mode]
        if use_llm and chosen:
            try:
                order,extra=rerank_with_llm(q,candidates[:6]);by_id={c.cause_id:c for c in candidates}
                chosen=[by_id[cid] for cid in order]
                chosen.extend([c for c in candidates if c.cause_id not in order][:max(0,3-len(chosen))])
                chosen=chosen[:3]
                questions=unique(questions+extra,10)
                mode_label+=' + OpenAI LLM 제한적 재순위화'
            except Exception as e:
                warnings.append(f'LLM 재순위화 실패({type(e).__name__}): 기존 검색 순위 사용')
        for rank,c in enumerate(chosen,1): c.rank=rank
        if any(ci.verification=='synthetic' for c in chosen for ci in c.citations):
            warnings.append('가상 Mock 데이터에 기반한 연구용 분석입니다. 실제 설비의 승인된 기술자료가 아닙니다.')
        if chosen and chosen[0].score < .28:
            warnings.append('상위 결과와 입력 조건의 일치도가 낮습니다. 추가 정보 또는 자료 보강이 필요합니다.')
        if q.domain=='battery' and any(c.risk_level=='high' for c in chosen):
            warnings.append('배터리 설비 고위험 시나리오: 작업·통전·분해·운전조건 변경은 별도의 자격자와 안전 승인 없이는 진행하지 마세요.')
        return AgentResult(domain=q.domain,status='PROVISIONAL' if questions or warnings else 'READY',
            mode=mode_label,warnings=warnings,questions=questions,candidates=chosen,
            retrieved_sources=[citation(h) for h in hits],
            elapsed_seconds=round(time.perf_counter()-start,4),safety_notice=SAFETY_NOTE)
