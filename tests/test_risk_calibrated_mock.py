"""Numerical self-consistency of synthetic risk scenarios; not field-model validation."""
import pytest
from fastapi.testclient import TestClient
from main import app
from agent.risk_model import all_profiles,build_profile_timeseries,SHIFT_MINUTES,PLAN
from agent.process_sim import CAUSE_LOCATION

CLIENT=TestClient(app)


def test_all_40_profiles_cover_exactly_40_cause_ids_and_are_editable():
    profiles=all_profiles()
    assert set(profiles)==set(CAUSE_LOCATION)
    assert len(profiles)==40
    assert len({(p['onset_min'],p['failure_mode'],p['baseline_diagnosis_min'],p['repair_min'],p['speed_loss_pct']) for p in profiles.values()})==40
    assert all(p['synthetic'] and not p['estimated_from_field_data'] for p in profiles.values())
    assert all(p['assisted_diagnosis_min']<=p['baseline_diagnosis_min'] for p in profiles.values())


@pytest.mark.parametrize('cause_id',list(CAUSE_LOCATION))
def test_shift_curve_consistency_for_every_cause(cause_id):
    result=build_profile_timeseries(cause_id)
    p=result['profile']
    assert len(result['baseline'])==len(result['agent_assisted'])==21
    for arm in ('baseline','agent_assisted'):
        points=result[arm]
        assert points[-1]['shift_elapsed_min']==SHIFT_MINUTES
        prev_output=prev_good=prev_down=-0.01
        for tick,x in enumerate(points):
            assert x['tick']==tick
            assert 0<=x['utilization_pct']<=100
            assert 0<=x['downtime_pct']<=100
            assert abs((x['utilization_pct']+x['downtime_pct'])-100)<0.11
            assert x['cumulative_output_units']>=prev_output
            assert x['cumulative_good_units']>=prev_good
            assert x['cumulative_good_units']<=x['cumulative_output_units']+1e-5
            assert x['cumulative_downtime_min']>=prev_down
            assert x['cumulative_downtime_min']<=x['shift_elapsed_min']
            assert sum(x['downtime_reason_minutes'].values())==x['cumulative_downtime_min']
            prev_output=x['cumulative_output_units']; prev_good=x['cumulative_good_units']; prev_down=x['cumulative_downtime_min']
            if tick:
                assert x['oee_pct']==pytest.approx(x['utilization_pct']*x['performance_pct']*x['quality_pct']/10000,abs=0.2)
        assert points[-1]['cumulative_output_units']<=PLAN[p['domain']]['target']+.1
    base,whatif=result['baseline'],result['agent_assisted']
    assert whatif[-1]['cumulative_downtime_min']<=base[-1]['cumulative_downtime_min']
    assert whatif[-1]['cumulative_good_units']>=base[-1]['cumulative_good_units']-0.2
    before=[x['tick'] for x in base if x['shift_elapsed_min']<p['onset_min']]
    assert all(base[t]['cumulative_downtime_min']==whatif[t]['cumulative_downtime_min'] for t in before)
    assert result['phases_baseline']['recovered_min']-result['phases_whatif']['recovered_min']==(p['baseline_diagnosis_min']-p['assisted_diagnosis_min'])


def test_modes_have_different_outputs_and_downtime_impacts():
    lub={r['cause_id']:r for r in CLIENT.get('/api/risk-comparison',params={'domain':'lubricants'}).json()['rows']}
    bat={r['cause_id']:r for r in CLIENT.get('/api/risk-comparison',params={'domain':'battery'}).json()['rows']}
    assert len(lub)==len(bat)==20
    a=bat['BAT-ROOM-A']; b=bat['BAT-COAT-A']
    assert a['baseline_downtime_min']>b['baseline_downtime_min']
    assert a['baseline_availability_pct']<b['baseline_availability_pct']
    assert len({(v['baseline_downtime_min'],v['baseline_oee_pct'],v['baseline_good_units']) for v in lub.values()})==20
    assert len({(v['baseline_downtime_min'],v['baseline_oee_pct'],v['baseline_good_units']) for v in bat.values()})==20


def test_api_separates_actual_from_whatif_and_includes_reasons():
    d=CLIENT.get('/api/process-simulation',params={'domain':'lubricants','cause_id':'LUB-BLEND-A','tick':20}).json()
    assert d['risk_profile']['synthetic'] is True
    assert d['predictive_maintenance']['auto_executed'] is False
    assert d['predictive_maintenance']['approved'] is False
    assert d['risk_impact']['cumulative_downtime_min']==sum(d['risk_impact']['downtime_reasons_min'].values())
    assert d['production_info']['planned_output_per_shift']==4800
    assert d['production_info']['oee_pct']<=100
    assert d['production_info']['elapsed_planned_minutes']==480
    assert d['risk_timeline']['baseline']['recovered_min']>=d['risk_timeline']['whatif']['recovered_min']


def test_simulation_web_has_visual_risk_breakdown():
    html=CLIENT.get('/').text
    for token in ('id="simRiskPanel"','id="riskOEE"','id="riskLossReasons"','id="riskComparePanel"','loadRiskComparison()', 'id="riskDownMin"'):
        assert token in html
