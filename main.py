"""Local web prototype. No account / production control / background jobs."""
from __future__ import annotations
import csv
import io
import json
import os
from pathlib import Path
from threading import RLock
from fastapi import FastAPI, HTTPException, File, UploadFile, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from agent.core import TroubleshootingAgent, ROOT, load_knowledge
from agent.models import TroubleInput, SourceRecord, HumanRecord, ExpertReview, Domain
from agent.evaluation import load_cases, run_experiment
from agent.process_sim import list_scenarios,simulate
from agent.risk_model import all_profiles,build_profile_timeseries
from agent.research_eval import BenchmarkRequest, load_mock_benchmark, evaluate_benchmark

app = FastAPI(title='JH CP | Manufacturing Troubleshooting RAG Agent', version='1.0.0')
_lock = RLock()
_custom = ROOT / 'data' / 'knowledge_custom.json'
_agent = TroubleshootingAgent(load_knowledge(_custom if _custom.exists() else ROOT/'data'/'knowledge.json'))


class AnalyzeRequest(BaseModel):
    data: TroubleInput
    retrieval_mode: str = Field(default='hybrid', pattern='^(hybrid|baseline|semantic_hybrid)$')
    use_llm: bool = False


class EvalRequest(BaseModel):
    domain: str = Field(default='all', pattern='^(all|lubricants|battery)$')
    include_semantic: bool = False
    human_results: list[HumanRecord] = Field(default_factory=list)
    expert_reviews: list[ExpertReview] = Field(default_factory=list)


@app.get('/')
def home():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/api/health')
def health():
    with _lock:
        count = len(_agent.records)
    return {'status':'ok','records':count,'by_domain':{d:sum(r.domain==d for r in _agent.records) for d in ('lubricants','battery')},
            'llm_configured':bool(os.getenv('OPENAI_API_KEY')),
            'embedding_local_configured':bool(os.getenv('EMBEDDING_MODEL_PATH')),
            'sample_data':all(r.verification=='synthetic' for r in _agent.records)}


@app.get('/api/process-scenarios')
def process_scenarios(domain: Domain = 'lubricants'):
    with _lock:
        return list_scenarios(_agent.records, domain)


@app.get('/api/process-simulation')
def process_simulation(domain: Domain = 'lubricants', cause_id: str = Query(min_length=4, max_length=100),
                       tick: int = Query(default=6,ge=0,le=20)):
    with _lock:
        try:
            return simulate(_agent.records,domain,cause_id,tick)
        except ValueError as exc:
            raise HTTPException(status_code=422,detail=str(exc)) from exc


@app.get('/api/risk-comparison')
def risk_comparison(domain: Domain = 'lubricants'):
    """Synthetic what-if shift comparison, separated from ground-truth research evaluation."""
    rows=[]
    for cid,p in all_profiles().items():
        if p['domain']!=domain:
            continue
        history=build_profile_timeseries(cid)
        b=history['baseline'][-1]
        a=history['agent_assisted'][-1]
        rows.append({
          'cause_id':cid, 'stage_id':p['stage_id'], 'failure_mode':p['failure_mode'],
          'severity':p['severity'],'onset_min':p['onset_min'],
          'baseline_diagnosis_min':p['baseline_diagnosis_min'],
          'agent_diagnosis_assumption_min':p['assisted_diagnosis_min'],
          'baseline_availability_pct':b['utilization_pct'],
          'whatif_availability_pct':a['utilization_pct'],
          'baseline_downtime_min':b['cumulative_downtime_min'],
          'whatif_downtime_min':a['cumulative_downtime_min'],
          'baseline_oee_pct':b['oee_pct'],'whatif_oee_pct':a['oee_pct'],
          'baseline_good_units':b['cumulative_good_units'],
          'whatif_good_units':a['cumulative_good_units'],
          'unit':'L' if domain=='lubricants' else 'cells',
          'note':'8h synthetic shift, no field validation or automatic control',
        })
    return {'domain':domain,'is_mock':True,'rows':rows,
      'warning':'사례별 숫자는 가정값입니다. Agent 적용으로 실제 가동율이 향상된다는 근거가 아닙니다.'}


@app.get('/api/example')
def example(domain: Domain = 'lubricants'):
    return next(c.input.model_dump() for c in load_cases() if c.input.domain == domain)


@app.get('/api/sources')
def sources(domain: str = Query(default='all',pattern='^(all|lubricants|battery)$')):
    with _lock:
        return [dict(id=r.id, title=r.title, domain=r.domain, equipment=r.equipment,
                     cause_id=r.cause_id, verification=r.verification, source=r.source)
                for r in _agent.records if domain == 'all' or r.domain == domain]


@app.post('/api/analyze')
def analyze(req: AnalyzeRequest):
    with _lock:
        try:
            result = _agent.analyze(req.data, req.retrieval_mode, req.use_llm)
        except (ValueError, RuntimeError, ImportError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result.model_dump()


@app.post('/api/evaluate')
def evaluate(req: EvalRequest):
    cases = [c for c in load_cases() if req.domain == 'all' or c.input.domain == req.domain]
    with _lock:
        try:
            return run_experiment(_agent, cases, req.human_results, req.expert_reviews,
                                  include_semantic=req.include_semantic)
        except (ValueError, RuntimeError, ImportError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get('/api/research/mock-benchmark')
def research_mock_benchmark():
    """An independent toy benchmark: same source KB, changed/stable Alarm pairs."""
    return evaluate_benchmark(load_mock_benchmark())

@app.get('/api/research/mock-benchmark-dataset')
def research_mock_benchmark_dataset():
    return load_mock_benchmark().model_dump()

@app.post('/api/research/offline-benchmark')
def research_offline_benchmark(req: BenchmarkRequest):
    """Local-only JSON benchmark; actual case data is never persisted or sent to LLM."""
    try:
        return evaluate_benchmark(req)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get('/api/research/offline-template')
def research_offline_template():
    return FileResponse(ROOT/'data'/'offline_benchmark_template.json',
                        media_type='application/json',filename='offline_benchmark_template.json')


@app.post('/api/upload-knowledge')
async def upload_knowledge(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith('.json'):
        raise HTTPException(415, 'JSON 파일만 지원합니다.')
    data = await file.read(2_000_001)
    if len(data) > 2_000_000:
        raise HTTPException(413, '최대 2 MB까지 지원합니다.')
    try:
        raw = json.loads(data.decode('utf-8-sig'))
        if not isinstance(raw, list) or not 1 <= len(raw) <= 1000:
            raise ValueError('1~1000개 문서로 구성된 JSON 배열이어야 합니다.')
        new_records = [SourceRecord.model_validate(v) for v in raw]
        ids = [r.id for r in new_records]
        if len(ids) != len(set(ids)):
            raise ValueError('문서 ID 중복')
        # Never quietly accept unverified documentation as grounded source evidence.
        if any(r.verification == 'unverified' for r in new_records):
            raise ValueError('검증되지 않은 자료는 검색에서 제외됩니다. 검증 상태를 먼저 점검해 주세요.')
        if any(not r.cause_id.startswith('LUB-' if r.domain == 'lubricants' else 'BAT-') for r in new_records):
            raise ValueError('사업 도메인과 원인 ID 접두어(LUB-/BAT-)가 일치해야 합니다.')
        new_agent = TroubleshootingAgent(new_records)
    except Exception as exc:
        raise HTTPException(status_code=422,detail=f'지식 데이터 검증 실패: {exc}') from exc
    with _lock:
        # Save only after validation; replacing the active local dataset is explicit.
        _custom.write_text(json.dumps([r.model_dump() for r in new_records],ensure_ascii=False,indent=2),encoding='utf-8')
        global _agent
        _agent = new_agent
    return {'ok':True,'records':len(new_records),'message':'지식베이스를 로컬 파일로 교체했습니다.'}


@app.post('/api/reset-knowledge')
def reset_knowledge():
    global _agent
    with _lock:
        _agent = TroubleshootingAgent(load_knowledge(ROOT/'data'/'knowledge.json'))
        if _custom.exists():
            _custom.unlink()
    return {'ok':True,'records':len(_agent.records)}


@app.post('/api/parse-human-csv')
async def parse_human_csv(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith('.csv'):
        raise HTTPException(status_code=415,detail='CSV 파일만 지원합니다.')
    data = await file.read(500_001)
    if len(data)>500_000:
        raise HTTPException(status_code=413,detail='최대 500 KB')
    try:
        rows = list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
        if len(rows)>1000:
            raise ValueError('수작업 결과는 최대 1000건까지입니다.')
        humans=[]
        for row in rows:
            clean = {k:v for k,v in row.items() if v is not None and str(v).strip()}
            humans.append(HumanRecord.model_validate(clean))
        return {'human_results':[h.model_dump() for h in humans]}
    except Exception as exc:
        raise HTTPException(422,f'CSV 파싱 실패: {exc}') from exc



@app.get('/api/human-template')
def human_template():
    return FileResponse(ROOT / 'data' / 'human_results_template.csv',
        media_type='text/csv',filename='human_results_template.csv')


@app.get('/api/expert-template')
def expert_template():
    return FileResponse(ROOT / 'data' / 'expert_review_template.csv',
        media_type='text/csv',filename='expert_review_template.csv')


@app.post('/api/parse-expert-csv')
async def parse_expert_csv(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith('.csv'):
        raise HTTPException(415,'CSV 파일만 지원합니다.')
    data = await file.read(500_001)
    if len(data)>500_000:
        raise HTTPException(413,'최대 500 KB')
    try:
        rows=list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
        if len(rows)>1000:
            raise ValueError('전문가 평가 최대 1000건')
        values=[ExpertReview.model_validate({k:v for k,v in row.items() if v is not None and v.strip()}) for row in rows]
        return {'expert_reviews':[r.model_dump() for r in values]}
    except Exception as exc:
        raise HTTPException(422,f'CSV 파싱 실패: {exc}') from exc


if __name__ == '__main__':
    if os.getenv('JHCP_AUTO_OPEN_BROWSER') == '1':
        from threading import Thread
        from agent.browser_launcher import open_when_ready
        Thread(target=open_when_ready, daemon=True, name='open-factoryscope-browser').start()
    import uvicorn
    uvicorn.run('main:app', host='127.0.0.1', port=8000, reload=False)
