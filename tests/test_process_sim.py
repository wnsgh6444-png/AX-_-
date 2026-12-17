"""Verification for mock simulator only; not a plant accuracy/safety qualification."""
import pytest
from fastapi.testclient import TestClient
from main import app
from agent.process_sim import CAUSE_LOCATION, PROCESS_REFERENCES,STATIONS

client=TestClient(app)

@pytest.mark.parametrize('domain,expected', [('lubricants',8),('battery',10)])
def test_business_process_catalog_and_stages(domain,expected):
    listing=client.get('/api/process-scenarios',params={'domain':domain})
    assert listing.status_code==200
    data=listing.json()
    assert len(data['scenarios'])==20
    assert all(s['cause_id'].startswith('LUB-' if domain=='lubricants' else 'BAT-') for s in data['scenarios'])
    assert len(data['references'])>=2
    assert all(src['url'].startswith('https://') for src in data['references'])
    output=client.get('/api/process-simulation',params={'domain':domain,'cause_id':data['scenarios'][0]['cause_id'],'tick':6})
    assert output.status_code==200
    result=output.json()
    assert result['is_mock'] is True
    assert len(result['stages'])==expected
    assert len(result['hazards'])==1
    assert sum(stage['anomaly'] for stage in result['stages'])==1
    assert sum(stage['bottleneck'] for stage in result['stages'])==1
    assert result['bottleneck_stage_id']==result['hazards'][0]['stage_id']
    assert any(src['verification']=='synthetic' for src in result['hazards'][0]['sources'])
    assert result['hazards'][0]['checks'] and result['hazards'][0]['resolution']


def test_all_mock_causes_have_stage_mapping():
    for domain in ('lubricants','battery'):
        catalog=client.get('/api/process-scenarios',params={'domain':domain}).json()
        stage_ids={s[0] for s in STATIONS[domain]}
        for s in catalog['scenarios']:
            assert s['cause_id'] in CAUSE_LOCATION
            assert s['stage_id'] in stage_ids
            resp=client.get('/api/process-simulation',params={'domain':domain,'cause_id':s['cause_id']})
            assert resp.status_code==200
            assert resp.json()['hazards'][0]['cause_id']==s['cause_id']


def test_bottleneck_degrades_with_synthetic_time_not_physics():
    params={'domain':'battery','cause_id':'BAT-COAT-A'}
    early=client.get('/api/process-simulation',params={**params,'tick':0}).json()
    late=client.get('/api/process-simulation',params={**params,'tick':20}).json()
    assert early['bottleneck_throughput_per_hour']>late['bottleneck_throughput_per_hour']
    assert early['hazards'][0]['stage_id']==late['hazards'][0]['stage_id']=='coating'
    assert '합성' in late['warning']


def test_cross_business_ids_are_rejected():
    r=client.get('/api/process-simulation',params={'domain':'battery','cause_id':'LUB-BLEND-A','tick':0})
    assert r.status_code==422
    assert client.get('/api/process-simulation',params={'domain':'lubricants','cause_id':'missing-xyz'}).status_code==422
    assert client.get('/api/process-simulation',params={'domain':'lubricants','cause_id':'LUB-FILL-A','tick':21}).status_code==422


def test_jh_cp_red_ui_and_clickable_hazard():
    html=client.get('/').text
    assert 'JH CP' in html
    assert 'FactoryScope' not in html
    assert 'id="simFlow"' in html
    assert 'hazard-spot' in html
    assert 'showHazardDetails' in html
    assert 'animation:hazardpulse' in html
    assert '#d51f35' in html
