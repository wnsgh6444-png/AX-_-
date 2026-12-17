"""Simulation integrity and incremental/live UI contracts; synthetic-only."""
from fastapi.testclient import TestClient
from main import app
from pathlib import Path
import pytest

client = TestClient(app)

@pytest.mark.parametrize('domain', ['lubricants','battery'])
def test_all_20_scenarios_appear_in_each_domain(domain):
    scenarios = client.get('/api/process-scenarios', params={'domain':domain}).json()['scenarios']
    assert len(scenarios)==20
    assert len({s['cause_id'] for s in scenarios})==20
    for s in scenarios:
        r = client.get('/api/process-simulation', params={'domain':domain,'cause_id':s['cause_id'],'tick':10})
        assert r.status_code==200
        data=r.json()
        assert data['hazards'][0]['stage_id']==s['stage_id']
        assert data['predictive_maintenance']['auto_executed'] is False
        assert data['predictive_maintenance']['approved'] is False
        assert data['is_mock'] is True

@pytest.mark.parametrize('domain,scenario', [('lubricants','LUB-XMIX-C'),('battery','BAT-XCOAT-C')])
def test_predictive_projection_preserves_uptime_downtime_identity(domain,scenario):
    for tick in (0,4,5,6,10,20):
        obj=client.get('/api/process-simulation',params={'domain':domain,'cause_id':scenario,'tick':tick}).json()
        t=obj['trend']['current']
        f=obj['predictive_maintenance']
        assert abs((t['baseline_utilization_pct']+t['baseline_downtime_pct'])-100)<0.11
        assert abs((t['agent_utilization_pct']+t['agent_downtime_pct'])-100)<0.11
        assert t['agent_improvement_pct_points'] >= 0
        assert f['projected_downtime_reduction_pct_points'] >= 0
        assert f['review_required'] is True
    early=client.get('/api/process-simulation',params={'domain':domain,'cause_id':scenario,'tick':3}).json()['trend']['current']
    late=client.get('/api/process-simulation',params={'domain':domain,'cause_id':scenario,'tick':20}).json()['trend']['current']
    assert early['agent_improvement_pct_points']==0
    assert late['agent_improvement_pct_points']>0


def test_live_ui_increments_without_future_series_and_has_shared_maintenance_tab():
    html=(Path(__file__).resolve().parents[1]/'static'/'index.html').read_text()
    for mark in ('id="tab-maintenance"','id="pmUptimeChart"','id="pmDowntimeChart"',
                 'function animateLiveCharts(', 'requestAnimationFrame(frame)',
                 'function renderTrendCharts(d,', 'function renderMaintenance(d,',
                 'data-current-second', 'simVisualTick', 'id="simPlay"', 'id="pmPlay"'):
        assert mark in html
