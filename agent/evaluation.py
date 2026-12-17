"""Reproducible two-domain evaluation. Mock metrics != real-world effectiveness."""
from __future__ import annotations
import json
import math
from pathlib import Path
from statistics import mean
from typing import Any
from .core import TroubleshootingAgent,ROOT
from .models import EvaluationCase,HumanRecord,ExpertReview

EVALUATION_PATH=ROOT/'data'/'evaluation_holdout.json'

def load_cases(path:Path=EVALUATION_PATH)->list[EvaluationCase]:
    return [EvaluationCase.model_validate(x) for x in json.loads(path.read_text(encoding='utf-8'))]

def avg(xs):return round(mean(xs),4) if xs else None

def wilson_interval(successes:int,n:int,z:float=1.96):
    if n==0:return None
    p=successes/n
    center=(p+z*z/(2*n))/(1+z*z/n)
    radius=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return [round(max(0,center-radius),4),round(min(1,center+radius),4)]

def run_experiment(agent:TroubleshootingAgent,cases:list[EvaluationCase],
                   humans:list[HumanRecord]|None=None,
                   expert_reviews:list[ExpertReview]|None=None,
                   include_semantic:bool=False)->dict[str,Any]:
    if len({c.case_id for c in cases})!=len(cases):raise ValueError('평가 사례 ID 중복')
    kb_ids={r.id for r in agent.records}
    if kb_ids & {c.case_id for c in cases}:raise ValueError('평가 ID가 검색 문서와 중복됨')
    kb_causes={(r.domain,r.cause_id) for r in agent.records}
    for c in cases:
        if (c.input.domain,c.true_cause_id) not in kb_causes:
            # Record the gap rather than silently excluding cases from denominator.
            pass
    hmap={r.case_id:r for r in humans or []}
    if len(hmap)!=len(humans or []):raise ValueError('수작업 평가 ID 중복')
    unknown_h=set(hmap)-{c.case_id for c in cases}
    if unknown_h:raise ValueError(f'알 수 없는 수작업 사례 ID: {sorted(unknown_h)}')
    modes=['baseline','hybrid']+(['semantic_hybrid'] if include_semantic else [])
    details=[]
    for c in cases:
        row={'case_id':c.case_id,'domain':c.input.domain,'category':c.category,
             'difficulty':c.difficulty,'truth_cause_id':c.true_cause_id}
        for mode in modes:
            out=agent.analyze(c.input,retrieval_mode=mode,use_llm=False)
            ids=[x.cause_id for x in out.candidates]
            truth_rank=ids.index(c.true_cause_id)+1 if c.true_cause_id in ids else None
            if truth_rank is None:
                failure=('DATA_GAP' if (c.input.domain,c.true_cause_id) not in kb_causes
                         else ('RETRIEVAL_OR_CANDIDATE_MISS' if out.retrieved_sources else 'RETRIEVAL_FAILURE'))
            elif truth_rank>1:failure='RANKING_ERROR'
            else:failure='NO_TOP1_ERROR'
            row[mode]={
                'ranked_cause_ids':ids,'true_rank':truth_rank,'top1':int(truth_rank==1),
                'top3':int(truth_rank is not None),'reciprocal_rank':1/truth_rank if truth_rank else 0,
                'seconds':out.elapsed_seconds,'source_count':len(out.retrieved_sources),
                'citation_coverage':int(bool(out.candidates) and all(bool(x.citations) for x in out.candidates)),
                'failure_type':failure,'status':out.status,
            }
        human=hmap.get(c.case_id)
        if human:
            ranks=[human.manual_rank1,human.manual_rank2,human.manual_rank3]
            rank=ranks.index(c.true_cause_id)+1 if c.true_cause_id in ranks else None
            row['manual']={'seconds':human.manual_seconds,
                'ai_assisted_total_seconds':human.ai_assisted_total_seconds,
                'ranked_cause_ids':ranks,'true_rank':rank,'top1':int(rank==1),
                'top3':int(rank is not None),'reciprocal_rank':1/rank if rank else 0,
                'evidence_score':human.evidence_score,'inspection_score':human.inspection_score,
                'action_score':human.action_score}
        details.append(row)

    def summarize(rows,mode):
        data=[r[mode] for r in rows if mode in r]
        n=len(data)
        return dict(evaluated_cases=n,
            top1_accuracy=round(sum(x['top1'] for x in data)/n,4) if n else None,
            top3_accuracy=round(sum(x['top3'] for x in data)/n,4) if n else None,
            top1_wilson_95pct=wilson_interval(sum(x['top1'] for x in data),n),
            mrr_at_3=avg([x['reciprocal_rank'] for x in data]),
            avg_analysis_seconds=avg([x['seconds'] for x in data]),
            citation_coverage=avg([x['citation_coverage'] for x in data if 'citation_coverage' in x]),
            failure_counts={key:sum(x.get('failure_type')==key for x in data) for key in
                           ('DATA_GAP','RETRIEVAL_FAILURE','RETRIEVAL_OR_CANDIDATE_MISS','RANKING_ERROR')},
        )
    summary={m:summarize(details,m) for m in modes}
    if humans:
        summary['manual']=summarize(details,'manual')
        paired=[r for r in details if 'manual' in r and r['manual']['ai_assisted_total_seconds'] is not None]
        if paired:
            before=sum(r['manual']['seconds'] for r in paired)
            after=sum(r['manual']['ai_assisted_total_seconds'] for r in paired)
            summary.update(paired_time_reduction_pct=round((before-after)/before*100,2),
                paired_cases=len(paired),paired_manual_avg_seconds=avg([r['manual']['seconds'] for r in paired]),
                paired_ai_assisted_avg_seconds=avg([r['manual']['ai_assisted_total_seconds'] for r in paired]))
    if expert_reviews:
        known={c.case_id for c in cases};seen=set();ratings={m:[] for m in modes+['manual']}
        for r in expert_reviews:
            if r.case_id not in known:raise ValueError(f'평가 사례 없음: {r.case_id}')
            if r.method not in ratings:raise ValueError(f'평가 방법 없음: {r.method}')
            key=(r.case_id,r.method,r.reviewer_id)
            if key in seen:raise ValueError(f'중복 전문가 평가: {key}')
            seen.add(key);ratings[r.method].append(r)
        summary['expert_reviews']={m:dict(rating_count=len(items),
           evidence_mean=avg([x.evidence_score for x in items]),
           inspection_mean=avg([x.inspection_score for x in items]),
           action_mean=avg([x.action_score for x in items]))
           for m,items in ratings.items() if items}
    per_domain={domain:{m:summarize([r for r in details if r['domain']==domain],m)
                       for m in modes+(['manual'] if humans else [])}
                for domain in ('lubricants','battery')}
    return dict(dataset_type='가상 Mock 시나리오 기반 기능 검증: 실제 설비 성능 아님',
                knowledge_count=len(agent.records),evaluation_cases_not_indexed=True,
                mock_scenario_templates_shared_with_kb=True,
                llm_used=False,modes=modes,summary=summary,per_domain=per_domain,
                details=details,limitations=[
                    'MOCK 평가와 검색 문서의 ID는 분리했으나 시나리오 템플릿과 생성 규칙은 공유하므로 실제 일반화 성능을 측정하지 않음',
                    '개선 검색과 기준선 검색의 성능은 작업자 수작업 분석 정확도와 다름',
                    '컴퓨터 실행시간에는 설비 확인·근거 검토·작업자 승인 시간이 포함되지 않음',
                    '수작업 및 AI 보조 업무의 종단간 시간을 둘 다 측정해야만 시간 단축률을 계산함',
                    '검색된 문서에 출처가 있다는 것과 실제 근거/점검/조치가 적절한 것은 서로 다름',
                    '가상 자료의 수치, 운전 조건은 승인된 제조사 기준값이 아님',
                    '소수의 모의 사례와 양쪽 사업 도메인에 동일하게 맞춰진 데이터로 실증 결론을 내릴 수 없음'])
