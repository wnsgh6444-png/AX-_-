"""Professor-requested evaluation isolation and leakage prevention tests."""
import copy
import pytest
from fastapi.testclient import TestClient
from main import app
from agent.research_eval import load_mock_benchmark, evaluate_benchmark, leakage_checks, ClaimReview,OperatorRecord

CLIENT=TestClient(app)

def test_synthetic_changed_stable_pairs_have_different_incidents():
    req=load_mock_benchmark()
    assert req.domain=='lubricants'
    assert len(req.cases)==4 and len(req.references)==5
    assert len({c.incident_group_id for c in req.cases})==4
    for kind,expected_unique_causes in [('cause_changes',2),('cause_stable',1)]:
        pair=[c for c in req.cases if c.pair_kind==kind]
        assert len(pair)==2 and pair[0].input.alarm==pair[1].input.alarm
        assert pair[0].input.symptom==pair[1].input.symptom
        assert len({p.gold_cause_id for p in pair})==expected_unique_causes

def test_retrieval_and_reasoning_are_independent_metrics():
    result=evaluate_benchmark(load_mock_benchmark())
    assert result['model_docs_fixed'] and result['case_count']==4
    assert result['leakage_audit']['incident_overlap']==0
    a,b=result['summary']['symptom_alarm'],result['summary']['context']
    assert b['retrieval_recall_at_3']>=a['retrieval_recall_at_3']
    assert b['cause_top1_accuracy']>=a['cause_top1_accuracy']
    assert a['unsupported_claim_rate'] is None
    assert 'reason_trace' in result['cases'][0]['context']
    assert len(result['cases'][0]['ablation'])==4

def test_gold_is_only_evaluation_side_not_query():
    req=load_mock_benchmark()
    out=evaluate_benchmark(req)
    # A wrong, evaluator-only gold label must not change retrieval/ranking traces.
    req.cases[0].gold_cause_id='LUB-BLEND-B'
    req.cases[0].gold_evidence_ids=['REF-LUB-B1']
    req.cases[0].gold_evidence_sections={'REF-LUB-B1':'3.2-1'}
    # The modified pair is intentionally inconsistent, so use independent case for this test.
    req.cases[0].pair_kind='independent';req.cases[1].pair_kind='independent'
    changed=evaluate_benchmark(req)
    assert out['cases'][0]['context']['retrieved']==changed['cases'][0]['context']['retrieved']
    assert out['cases'][0]['context']['cause_order']==changed['cases'][0]['context']['cause_order']

def test_reference_incident_overlap_fails_closed():
    req=load_mock_benchmark()
    req.references[0].incident_group_id=req.cases[0].incident_group_id
    with pytest.raises(ValueError,match='같은 사건'):leakage_checks(req)

def test_reference_template_overlap_fails_closed():
    req=load_mock_benchmark()
    req.references[0].template_family_id=req.cases[0].template_family_id
    with pytest.raises(ValueError,match='template_family_id'):leakage_checks(req)

def test_postmortem_is_not_in_search_knowledge():
    req=load_mock_benchmark();req.references[0].post_resolution=True
    with pytest.raises(ValueError,match='사후'):leakage_checks(req)

def test_fake_approved_reference_rejected():
    req=load_mock_benchmark()
    req.dataset_kind='approved_history'
    with pytest.raises(ValueError,match='사용 승인'):leakage_checks(req)

def test_incorrect_gold_evidence_section_rejected():
    req=load_mock_benchmark()
    req.cases[0].gold_evidence_sections={'REF-LUB-A1':'WRONG-SECTION'}
    with pytest.raises(ValueError,match='section'):leakage_checks(req)

def test_claim_reviews_only_when_actual_review_exists():
    req=load_mock_benchmark()
    base=evaluate_benchmark(req)
    assert base['summary']['context']['unsupported_claim_rate'] is None
    req.claim_reviews.append(ClaimReview(case_id=req.cases[0].case_id,mode='context',reviewed_claims=5,unsupported_claims=2,evidence_supported=False,unsafe_suggestion=True))
    result=evaluate_benchmark(req)
    assert result['summary']['context']['unsupported_claim_rate']==.4
    assert result['summary']['context']['unsafe_suggestion_count']==1

def test_diagnosis_and_recovery_metrics_must_be_separate():
    req=load_mock_benchmark()
    cid=req.cases[0].case_id
    req.operator_records=[OperatorRecord(case_id=cid,mode='manual',diagnosis_seconds=120,recovery_seconds=900,ranked_cause_ids=[req.cases[0].gold_cause_id]),
                          OperatorRecord(case_id=cid,mode='assisted',diagnosis_seconds=90,ranked_cause_ids=[req.cases[0].gold_cause_id])]
    data=evaluate_benchmark(req)['operator_comparison']
    assert data['paired_cases']==1 and data['diagnosis_time_reduction_pct']==25
    assert data['recovery_seconds_manual'] is None and data['recovery_seconds_assisted'] is None
    assert data['recovery_paired_cases']==0

def test_offline_api_and_ui():
    response=CLIENT.get('/api/research/mock-benchmark');assert response.status_code==200
    req=load_mock_benchmark()
    assert CLIENT.post('/api/research/offline-benchmark',json=req.model_dump()).status_code==200
    html=CLIENT.get('/').text
    assert '교수님 피드백 검증' in html and 'researchReport' in html
    assert 'runProfessorBenchmark' in html and 'uploadOfflineBenchmark' in html

def test_cross_domain_mock_rejected():
    req=load_mock_benchmark();req.domain='battery'
    assert CLIENT.post('/api/research/offline-benchmark',json=req.model_dump()).status_code==422
