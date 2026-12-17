"""Synthetic research demo regression tests: no claims about field accuracy."""
import json
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from agent.core import TroubleshootingAgent
from agent.evaluation import load_cases,run_experiment
from agent.models import TroubleInput,SourceRecord,HumanRecord,ExpertReview
from main import app

A=TroubleshootingAgent()
CLIENT=TestClient(app)
CASES=load_cases()
LUB=[c for c in CASES if c.input.domain=='lubricants']
BAT=[c for c in CASES if c.input.domain=='battery']


def test_dataset_sizes_and_types():
    assert len(A.records)==80 and len(CASES)==24
    assert len(LUB)==len(BAT)==12
    assert all(r.verification=='synthetic' for r in A.records)
    assert not ({c.case_id for c in CASES} & {r.id for r in A.records})

@pytest.mark.parametrize('domain,case', [('lubricants',LUB[0]),('battery',BAT[0])])
def test_grounded_top_causes(domain,case):
    result=A.analyze(case.input)
    assert result.domain==domain
    assert result.candidates[0].cause_id==case.true_cause_id
    assert 1<=len(result.candidates)<=3
    assert all(x.citations and x.checks and x.basis and x.actions for x in result.candidates)
    assert all(ci.source_id in {r.id for r in A.records if r.domain==domain}
               for x in result.candidates for ci in x.citations)

@pytest.mark.parametrize('cases', [LUB,BAT])
def test_same_alarm_different_context(cases):
    a=A.analyze(cases[0].input)
    b=A.analyze(cases[1].input)
    assert cases[0].input.alarm==cases[1].input.alarm
    assert cases[0].input.equipment==cases[1].input.equipment
    assert a.candidates[0].cause_id != b.candidates[0].cause_id
    assert a.candidates[0].cause_id==cases[0].true_cause_id
    assert b.candidates[0].cause_id==cases[1].true_cause_id

def test_cross_domain_only_selected_category_returns():
    for c in (LUB[0],BAT[0]):
        out=A.analyze(c.input)
        ids={ci.source_id for candidate in out.candidates for ci in candidate.citations}
        assert all(r.domain==c.input.domain for r in A.records if r.id in ids)


def test_domain_required():
    with pytest.raises(ValidationError): TroubleInput(symptom='이상')
    with pytest.raises(ValidationError): TroubleInput(domain='food',symptom='이상')


def test_missing_input_requests_information():
    out=A.analyze(TroubleInput(domain='battery',equipment='전극 코터 BC-101'))
    assert out.status=='NEEDS_INPUT' and not out.candidates and out.questions


def test_no_knowledge_no_hallucination():
    out=TroubleshootingAgent([]).analyze(TroubleInput(domain='lubricants',symptom='예측할 수 없는 현상'))
    assert out.status=='NEEDS_EVIDENCE' and not out.candidates


def test_unverified_documents_excluded():
    raw=A.records[0].model_dump();raw['verification']='unverified'
    result=TroubleshootingAgent([SourceRecord.model_validate(raw)]).analyze(LUB[0].input)
    assert result.status=='NEEDS_EVIDENCE'


def test_source_citations_and_relative_score():
    out=A.analyze(LUB[0].input)
    assert all(0<=c.score<=1 for c in out.candidates)
    assert all(ci.source and ci.verification=='synthetic' for c in out.candidates for ci in c.citations)
    assert '확률' not in out.mode


def test_evaluation_per_domain_and_types():
    report=run_experiment(A,CASES)
    assert report['summary']['hybrid']['evaluated_cases']==24
    assert report['per_domain']['lubricants']['hybrid']['evaluated_cases']==12
    assert report['per_domain']['battery']['baseline']['evaluated_cases']==12
    assert report['mock_scenario_templates_shared_with_kb'] is True
    assert report['llm_used'] is False and 'manual' not in report['summary']
    assert report['summary']['hybrid']['top1_accuracy']>=report['summary']['baseline']['top1_accuracy']


def test_measured_total_time_only_with_real_entries():
    c=CASES[0]
    r=HumanRecord(case_id=c.case_id,manual_seconds=180,ai_assisted_total_seconds=120,manual_rank1=c.true_cause_id)
    report=run_experiment(A,[c],[r])
    assert report['summary']['paired_time_reduction_pct']==33.33
    no_assisted=run_experiment(A,[c],[HumanRecord(case_id=c.case_id,manual_seconds=180)])
    assert 'paired_time_reduction_pct' not in no_assisted['summary']


def test_expert_review_not_invented():
    c=CASES[0]
    r=ExpertReview(case_id=c.case_id,method='hybrid',reviewer_id='R1',evidence_score=4,
                   inspection_score=5,action_score=3)
    report=run_experiment(A,[c],expert_reviews=[r])
    assert report['summary']['expert_reviews']['hybrid']['evidence_mean']==4
    assert 'expert_reviews' not in run_experiment(A,[c])['summary']


def test_api_domains_and_samples():
    assert CLIENT.get('/').status_code==200
    health=CLIENT.get('/api/health').json()
    assert health['records']==80
    assert health['by_domain']=={'lubricants':40,'battery':40}
    for domain in ('lubricants','battery'):
        example=CLIENT.get('/api/example',params={'domain':domain}).json()
        assert example['domain']==domain
        sources=CLIENT.get('/api/sources',params={'domain':domain}).json()
        assert len(sources)==40 and all(x['domain']==domain for x in sources)
        r=CLIENT.post('/api/analyze',json={'data':example})
        assert r.status_code==200 and r.json()['domain']==domain


def test_api_invalid_inputs():
    assert CLIENT.post('/api/analyze',json={'data':{'symptom':'이상'}}).status_code==422
    assert CLIENT.get('/api/example',params={'domain':'unknown'}).status_code==422
    assert CLIENT.post('/api/analyze',json={'data':LUB[0].input.model_dump(),
        'retrieval_mode':'bad'}).status_code==422


def test_api_eval_domain_filter():
    r=CLIENT.post('/api/evaluate',json={'domain':'battery'})
    assert r.status_code==200
    data=r.json()
    assert len(data['details'])==12
    assert all(x['domain']=='battery' for x in data['details'])
    assert data['per_domain']['lubricants']['hybrid']['evaluated_cases']==0


def test_no_semantic_model_configuration_is_explicit(monkeypatch):
    monkeypatch.delenv('EMBEDDING_MODEL_PATH',raising=False)
    with pytest.raises(ValueError,match='EMBEDDING_MODEL_PATH'):
        A.analyze(LUB[0].input,retrieval_mode='semantic_hybrid')
    assert CLIENT.post('/api/analyze', json={'data':LUB[0].input.model_dump(),
                      'retrieval_mode':'semantic_hybrid'}).status_code == 422


def test_llm_no_key_falls_back(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY',raising=False)
    out=A.analyze(BAT[0].input,use_llm=True)
    assert out.candidates and '로컬 RAG' in out.mode and any('LLM' in x for x in out.warnings)


def test_llm_only_allowed_candidates(monkeypatch):
    import sys
    from types import SimpleNamespace
    class Response:output_text=json.dumps({'ranked_cause_ids':['INVENTED','LUB-BLEND-B'],
                      'additional_questions':['실험실 온도 보정값은?']})
    class Replies:
        def create(self,**kwargs):
            assert 'instructions' in kwargs
            return Response()
    class Client: responses=Replies()
    monkeypatch.setenv('OPENAI_API_KEY','mock-key')
    monkeypatch.setitem(sys.modules,'openai',SimpleNamespace(OpenAI=lambda **kwargs:Client()))
    out=A.analyze(LUB[0].input,use_llm=True)
    assert 'LLM' in out.mode
    assert out.candidates[0].cause_id=='LUB-BLEND-B'
    assert all(c.cause_id!='INVENTED' for c in out.candidates)


def test_invalid_upload_keeps_knowledge():
    count=CLIENT.get('/api/health').json()['records']
    r=CLIENT.post('/api/upload-knowledge',files={'file':('bad.json',b'{"error":true}','application/json')})
    assert r.status_code==422 and CLIENT.get('/api/health').json()['records']==count


def test_invalid_cross_domain_cause_rejected():
    record=A.records[0].model_dump();record['domain']='battery'
    r=CLIENT.post('/api/upload-knowledge',files={'file':('bad.json',
                     json.dumps([record]).encode('utf-8'),'application/json')})
    assert r.status_code==422


def test_csv_templates_and_parsing():
    for url in ('/api/human-template','/api/expert-template'):
        assert CLIENT.get(url).status_code==200
    content='case_id,manual_seconds,ai_assisted_total_seconds,manual_rank1\n'+LUB[0].case_id+',180,125,'+LUB[0].true_cause_id+'\n'
    r=CLIENT.post('/api/parse-human-csv',files={'file':('human.csv',content.encode(),'text/csv')})
    assert r.status_code==200 and r.json()['human_results'][0]['manual_seconds']==180


def test_ui_contains_domain_switch():
    text=CLIENT.get('/').text
    assert 'id="domain"' in text and '윤활유 사업' in text and '이차전지 배터리 사업' in text
