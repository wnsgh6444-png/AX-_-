"""Professor-feedback benchmark: frozen retrieval -> cause ranking -> annotation review.

All gold data remains evaluator-only. No manufacturing actions or production control.
Mock reference documents are independent *documents* but manually composed using the
same domain hypotheses; this is a smoke test, not a generalization estimate.
"""
from __future__ import annotations
from collections import defaultdict
from difflib import SequenceMatcher
from math import isfinite
from pathlib import Path
import json
from statistics import mean
from typing import Literal
from pydantic import BaseModel, Field, model_validator
from .models import TroubleInput, SourceRecord
from .retrieval import Retriever, Hit, norm
from .core import rank_causes_from_hits, ROOT

class AnnotatedReference(SourceRecord):
    incident_group_id: str = ''  # must be set for historical TROUBLE documents
    template_family_id: str = ''
    section_id: str = 'SEC-01'
    research_approved: bool = False
    approval_reference_id: str = ''
    post_resolution: bool = False

class GoldCase(BaseModel):
    case_id: str = Field(min_length=1, max_length=80)
    incident_group_id: str = Field(min_length=1)
    template_family_id: str = Field(min_length=1)
    input: TroubleInput  # pre-resolution information ONLY
    gold_cause_id: str = Field(min_length=1)
    gold_evidence_ids: list[str] = Field(min_length=1)
    gold_evidence_sections: dict[str,str] = Field(default_factory=dict)
    required_context_fields: list[str] = Field(min_length=1)
    pair_id: str = ''
    pair_kind: Literal['cause_changes','cause_stable','independent'] = 'independent'
    research_approved: bool = False
    approval_reference_id: str = ''
    # Never pass final diagnosis / repair into the model's input.
    sealed_resolution_note: str = ''

class ClaimReview(BaseModel):
    case_id: str
    mode: Literal['symptom_alarm','context']
    reviewed_claims: int = Field(ge=1)
    unsupported_claims: int = Field(ge=0)
    evidence_supported: bool | None = None
    unsafe_suggestion: bool = False
    @model_validator(mode='after')
    def count_valid(self):
        if self.unsupported_claims > self.reviewed_claims:
            raise ValueError('unsupported_claims cannot exceed reviewed_claims')
        return self

class OperatorRecord(BaseModel):
    case_id: str
    mode: Literal['manual','assisted']
    diagnosis_seconds: float = Field(ge=0)
    repair_wait_seconds: float | None = Field(default=None, ge=0)
    repair_action_seconds: float | None = Field(default=None, ge=0)
    recovery_seconds: float | None = Field(default=None, ge=0)
    ranked_cause_ids: list[str] = Field(default_factory=list)
    abstained: bool = False
    evidence_supported: bool | None = None
    unsafe_suggestion: bool = False
    @model_validator(mode='after')
    def verify_lengths(self):
        if len(self.ranked_cause_ids)>3 or len(set(self.ranked_cause_ids))!=len(self.ranked_cause_ids):
            raise ValueError('원인 후보는 서로 다른 최대 3개')
        return self

class BenchmarkRequest(BaseModel):
    domain: Literal['lubricants','battery'] = 'lubricants'
    dataset_kind: Literal['synthetic','approved_history'] = 'synthetic'
    references: list[AnnotatedReference] = Field(min_length=1,max_length=500)
    cases: list[GoldCase] = Field(min_length=1,max_length=200)
    claim_reviews: list[ClaimReview] = Field(default_factory=list)
    operator_records: list[OperatorRecord] = Field(default_factory=list)


def load_mock_benchmark()->BenchmarkRequest:
    return BenchmarkRequest.model_validate(json.loads((ROOT/'data'/'professor_mock_benchmark.json').read_text(encoding='utf-8')))


def leakage_checks(req: BenchmarkRequest) -> dict:
    ref_ids=[r.id for r in req.references]
    case_ids=[c.case_id for c in req.cases]
    incident_ids=[c.incident_group_id for c in req.cases]
    if len(ref_ids)!=len(set(ref_ids)) or len(case_ids)!=len(set(case_ids)) or len(incident_ids)!=len(set(incident_ids)):
        raise ValueError('문서·평가사례·incident_group_id 중복을 허용하지 않습니다')
    if set(ref_ids)&set(case_ids):
        raise ValueError('Reference 문서와 평가 Case ID가 중복됩니다')
    if any(x.domain!=req.domain for x in req.references) or any(x.input.domain!=req.domain for x in req.cases):
        raise ValueError('다른 사업 자료가 혼합되었습니다')
    if any(r.post_resolution for r in req.references):
        raise ValueError('사후 확정 원인/조치 보고서는 reference에 포함할 수 없습니다')
    if req.dataset_kind=='approved_history':
        if any(r.verification!='approved' or not r.research_approved or not r.approval_reference_id for r in req.references):
            raise ValueError('실제 이력 평가에는 사용 승인된 reference만 허용합니다')
        if any(not c.research_approved or not c.approval_reference_id for c in req.cases):
            raise ValueError('실제 이력 평가에는 사용 승인된 평가 사건만 허용합니다')
    else:
        if any(r.verification!='synthetic' for r in req.references):
            raise ValueError('Mock 벤치마크에는 synthetic reference만 사용합니다')
    ref_groups={r.incident_group_id for r in req.references if r.incident_group_id}
    if ref_groups & set(incident_ids):
        raise ValueError('같은 사건의 이력/복제 문서가 reference와 test에 함께 존재합니다')
    ref_templates={r.template_family_id for r in req.references if r.template_family_id}
    case_templates={c.template_family_id for c in req.cases}
    if ref_templates & case_templates:
        raise ValueError('동일 template_family_id가 reference와 test에 함께 존재합니다')
    # Conservative exact/near-copy check: symptom+condition+alarm only, never labels.
    for c in req.cases:
        for r in req.references:
            a=norm(' '.join([c.input.symptom,c.input.conditions,c.input.alarm]))
            b=norm(' '.join([r.symptom,r.conditions,r.alarm]))
            if a and b and len(a)>24 and len(b)>24 and SequenceMatcher(None,a,b).ratio()>.96:
                raise ValueError(f'평가 사건 {c.case_id}와 reference {r.id} 사이에 거의 동일한 초기정보가 있습니다')
    # Fail closed if gold evidence is not in the supplied fixed reference set.
    known=set(ref_ids)
    for c in req.cases:
        if not set(c.gold_evidence_ids).issubset(known):
            raise ValueError(f'Gold evidence 문서가 reference에 없음: {c.case_id}')
        if not set(c.gold_evidence_sections).issubset(set(c.gold_evidence_ids)):
            raise ValueError(f'Gold evidence section의 문서ID가 일치하지 않음: {c.case_id}')
        known_sections={r.id:r.section_id for r in req.references}
        if any(known_sections[doc] != section for doc,section in c.gold_evidence_sections.items()):
            raise ValueError(f'Gold evidence section 정보가 reference와 일치하지 않음: {c.case_id}')
        if not c.gold_cause_id.startswith('LUB-' if req.domain=='lubricants' else 'BAT-'):
            raise ValueError('Gold cause의 사업 ID가 일치하지 않습니다')
        if not any(r.cause_id==c.gold_cause_id for r in req.references if r.id in c.gold_evidence_ids):
            raise ValueError(f'Gold evidence와 cause의 연결이 일치하지 않음: {c.case_id}')
    grouped=defaultdict(list)
    for c in req.cases:
        if c.pair_kind!='independent': grouped[(c.pair_id,c.pair_kind)].append(c)
    for (pid,kind),group in grouped.items():
        if not pid or len(group)!=2: raise ValueError('짝 비교는 같은 pair_id의 서로 다른 두 사건이어야 합니다')
        a,b=group
        if (a.input.alarm!=b.input.alarm or a.input.symptom!=b.input.symptom):
            raise ValueError(f'{pid}: 쌍의 Alarm/증상이 달라 독립적인 Context 비교가 아닙니다')
        if a.input.conditions==b.input.conditions and a.input.context_tags==b.input.context_tags:
            raise ValueError(f'{pid}: Context가 동일합니다')
        if (kind=='cause_changes') != (a.gold_cause_id!=b.gold_cause_id):
            raise ValueError(f'{pid}: cause 변화/유지 annotation 불일치')
    return {'reference_count':len(req.references),'test_count':len(req.cases),'incident_overlap':0,
            'template_family_overlap':0,'near_exact_copy_overlap':0,'gold_label_not_used_in_query':True,
            'warning':'사건/템플릿 ID 및 근사문자열 중복 검사만으로 의미상 leakage를 완전히 차단할 수 없습니다. 전문가 수동 검토가 필요합니다.'}


def _stage(c:GoldCase,phase:str)->TroubleInput:
    q=c.input
    fields={'domain':q.domain, 'symptom':q.symptom}
    if phase in ('symptom_alarm','operating_context','inspection_result'):
        fields['alarm']=q.alarm
    if phase in ('operating_context','inspection_result'):
        for k in ('equipment','configuration','process','conditions','context_tags','measurements','product_grade'):
            fields[k]=getattr(q,k)
    if phase=='inspection_result':
        for k in ('feedback','observations','quality'):
            fields[k]=getattr(q,k)
    return TroubleInput.model_validate(fields)


def _diagnose(hits:list[Hit],gold:GoldCase,top_doc_count:int=5)->dict:
    ids=[h.record.id for h in hits]
    evidence_rank=next((idx+1 for idx,sid in enumerate(ids) if sid in gold.gold_evidence_ids),None)
    candidates=rank_causes_from_hits(hits,3)
    causes=[x.cause_id for x in candidates]
    rank=causes.index(gold.gold_cause_id)+1 if gold.gold_cause_id in causes else None
    if not hits:fail='NO_RETRIEVAL'
    elif evidence_rank is None:fail='GOLD_EVIDENCE_NOT_RETRIEVED'
    elif rank is None:fail='REASONING_OR_TOP3_MISS'
    elif rank>1:fail='WRONG_CAUSE_ORDER'
    else:fail='CORRECT_TOP1'
    return {'retrieved':[{'source_id':h.record.id,'cause_id':h.record.cause_id,'score':round(h.score,4),'section_id':h.record.section_id} for h in hits[:top_doc_count]],
            'evidence_rank':evidence_rank,'recall_at_3':int(evidence_rank is not None and evidence_rank<=3),
            'recall_at_5':int(evidence_rank is not None and evidence_rank<=5),
            'evidence_mrr':round(1/evidence_rank,4) if evidence_rank else 0,
            'cause_rank':rank,'cause_top1':int(rank==1),'cause_top3':int(rank is not None),
            'cause_mrr':round(1/rank,4) if rank else 0,
            'cause_order':causes,
            'reason_trace':[{'cause_id':x.cause_id,'basis':x.basis,'source_ids':[z.source_id for z in x.citations],
                             'relative_score':x.score} for x in candidates],
            'failure_type':fail,'abstained':not bool(hits),
            'has_citations':bool(candidates) and all(x.citations for x in candidates)}


def _aggregate(rows:list[dict],name:str)->dict:
    xs=[row[name] for row in rows]
    n=len(xs)
    def avg(key):return round(mean(x[key] for x in xs),4) if n else None
    return {'cases':n,'retrieval_recall_at_3':avg('recall_at_3'),'retrieval_recall_at_5':avg('recall_at_5'),
            'retrieval_mrr':avg('evidence_mrr'),'cause_top1_accuracy':avg('cause_top1'),
            'cause_top3_accuracy':avg('cause_top3'),'cause_mrr':avg('cause_mrr'),
            'citation_present_rate':avg('has_citations'),'abstention_count':sum(x['abstained'] for x in xs),
            'unsupported_claim_rate':None,'expert_evidence_support_rate':None}


def _review_summary(req:BenchmarkRequest)->dict:
    allowed={(c.case_id,mode) for c in req.cases for mode in ('symptom_alarm','context')}
    if any((r.case_id,r.mode) not in allowed for r in req.claim_reviews):
        raise ValueError('검토 대상에 없는 case/mode의 claim 리뷰입니다')
    result={}
    for mode in ('symptom_alarm','context'):
        group=[r for r in req.claim_reviews if r.mode==mode]
        nclaims=sum(x.reviewed_claims for x in group)
        valid=[x.evidence_supported for x in group if x.evidence_supported is not None]
        result[mode]={'reviewed_claims':nclaims,
                      'unsupported_claim_rate':round(sum(x.unsupported_claims for x in group)/nclaims,4) if nclaims else None,
                      'expert_evidence_support_rate':round(sum(valid)/len(valid),4) if valid else None,
                      'unsafe_suggestion_count':sum(x.unsafe_suggestion for x in group) if group else None}
    return result


def _human_comparison(req:BenchmarkRequest)->dict:
    known={c.case_id:c.gold_cause_id for c in req.cases}
    rows={}
    for x in req.operator_records:
        if x.case_id not in known:raise ValueError('사례에 없는 작업자 평가')
        k=(x.case_id,x.mode)
        if k in rows:raise ValueError('동일 사건/평가군 중복')
        rows[k]=x
    paired=[]
    for cid in known:
        a=rows.get((cid,'manual'));b=rows.get((cid,'assisted'))
        if a and b: paired.append((a,b,known[cid]))
    if not paired:return {'paired_cases':0,'diagnosis_seconds_manual':None,'diagnosis_seconds_assisted':None,
                          'diagnosis_time_reduction_pct':None,'recovery_seconds_manual':None,
                          'recovery_seconds_assisted':None,'note':'실제 수작업과 AI 지원의 짝지어진 실측 기록이 없습니다.'}
    m=mean(x.diagnosis_seconds for x,_,_ in paired); a=mean(x.diagnosis_seconds for _,x,_ in paired)
    both=[(x,y) for x,y,_ in paired if x.recovery_seconds is not None and y.recovery_seconds is not None]
    def rates(which):
        arr=[(x if which=='manual' else y, truth) for x,y,truth in paired]
        return {'top1':round(mean(int(bool(r.ranked_cause_ids) and r.ranked_cause_ids[0]==truth) for r,truth in arr),4),
                'top3':round(mean(int(truth in r.ranked_cause_ids[:3]) for r,truth in arr),4),
                'abstention_count':sum(r.abstained for r,_ in arr),'unsafe_suggestion_count':sum(r.unsafe_suggestion for r,_ in arr),
                'evidence_reviewed_count':sum(r.evidence_supported is not None for r,_ in arr)}
    return {'paired_cases':len(paired),'diagnosis_seconds_manual':round(m,2),
            'diagnosis_seconds_assisted':round(a,2),
            'diagnosis_time_reduction_pct':round((m-a)/m*100,2) if m else None,
            'recovery_seconds_manual':round(mean(x.recovery_seconds for x,_ in both),2) if both else None,
            'recovery_seconds_assisted':round(mean(y.recovery_seconds for _,y in both),2) if both else None,
            'recovery_paired_cases':len(both),'manual':rates('manual'),'assisted':rates('assisted'),
            'note':'복구 시간은 실측되어 양군에 존재하는 사건만 집계합니다. MTTR·MTBF·가동률 효과를 주장하지 않습니다.'}


def evaluate_benchmark(req:BenchmarkRequest)->dict:
    audit=leakage_checks(req)
    refs=Retriever(req.references)
    rows=[]
    for c in req.cases:
        baseline=_diagnose(refs.search(_stage(c,'symptom_alarm'),mode='hybrid',k=16),c)
        context=_diagnose(refs.search(_stage(c,'operating_context'),mode='hybrid',k=16),c)
        stages=[]
        for key in ('symptom_only','symptom_alarm','operating_context','inspection_result'):
            hits=refs.search(_stage(c,key),mode='hybrid',k=16)
            steps=_diagnose(hits,c)
            stages.append({'step':key,'gold_cause_rank':steps['cause_rank'],
                           'retrieval_recall_at_3':steps['recall_at_3'],
                           'top3':steps['cause_top3'],'mrr':steps['cause_mrr'],
                           'wrong_cause_count':len([x for x in steps['cause_order'] if x!=c.gold_cause_id]),
                           'source_ids':[x['source_id'] for x in steps['retrieved']]})
        rows.append({'case_id':c.case_id,'pair_id':c.pair_id,'pair_kind':c.pair_kind,
                     'domain':c.input.domain,'alarm':c.input.alarm,'symptom':c.input.symptom,
                     'condition':c.input.conditions,'gold_cause_id':c.gold_cause_id,
                     'gold_evidence_ids':c.gold_evidence_ids,'gold_evidence_sections':c.gold_evidence_sections,
                     'required_context_fields':c.required_context_fields,
                     'symptom_alarm':baseline,'context':context,'ablation':stages})
    summary={'symptom_alarm':_aggregate(rows,'symptom_alarm'),'context':_aggregate(rows,'context')}
    reviews=_review_summary(req)
    for mode in ('symptom_alarm','context'):
        summary[mode].update(reviews[mode])
    return {'dataset_kind':req.dataset_kind,'evaluation_type':'OFFLINE_DRY_RUN',
            'reasoning_mode':'fixed deterministic evidence-to-cause scoring; LLM OFF for controlled comparison',
            'model_docs_fixed':True,'retrieval_algorithm':'hybrid (same scorer for both input conditions)',
            'reference_count':len(req.references),
            'case_count':len(req.cases),'domain':req.domain,'leakage_audit':audit,
            'summary':summary,'cases':rows,'operator_comparison':_human_comparison(req),
            'evaluation_limits':['40개 기존 Mock는 별도의 기능검증 데이터이며 이 비교실험에는 사용하지 않습니다.',
                                 '독립 reference는 사람이 작성한 가상 매뉴얼입니다. 통계적 일반화 근거가 아닙니다.',
                                 '근거 문서 검색과 주장 내용의 정확한 뒷받침 여부는 별도 전문가 검토가 필요합니다.',
                                 'LLM 추론 효과는 현재 이 고정 비교에서 검증하지 않습니다.',
                                 '가동율 what-if 시뮬레이션은 실제 설비 효과 측정과 별도입니다.']}
