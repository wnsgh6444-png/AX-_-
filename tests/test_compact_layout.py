"""Visual-map geometry safety checks for the synthetic single-section prototype."""
from agent.core import TroubleshootingAgent
from agent.process_sim import simulate


def _overlap(a,b):
    return (a['x'] < b['x'] + b['w'] and a['x'] + a['w'] > b['x'] and
            a['y'] < b['y'] + b['h'] and a['y'] + a['h'] > b['y'])


def test_two_row_compact_floorplan_has_no_overlapping_station_cards():
    agent = TroubleshootingAgent()
    for domain,cause,expected in [('lubricants','LUB-BLEND-A',8),('battery','BAT-COAT-A',10)]:
        view = simulate(agent.records,domain,cause,tick=6)
        layout=view['layout']
        w,h=layout['canvas']['width'],layout['canvas']['height']
        assert (w,h)==(1200,500)
        assert layout['layout_type']=='two_row_serpentine'
        assert len(layout['stations'])==expected
        assert len(layout['routes'])==expected-1
        assert sorted({round(st['y']) for st in layout['stations']})==[87,321]
        for i,st in enumerate(layout['stations']):
            assert st['x']>=0 and st['y']>=0
            assert st['x']+st['w']<=w and st['y']+st['h']<=h
            for other in layout['stations'][i+1:]:
                assert not _overlap(st,other),f'overlapping station cards: {st["id"]}/{other["id"]}'
        for route in layout['routes']:
            assert len(route['points'])>=2
            for pt in route['points']:
                assert 0<=pt['x']<=w and 0<=pt['y']<=h


def test_hazard_marker_stays_on_its_station():
    agent=TroubleshootingAgent()
    for domain,cause in [('lubricants','LUB-FILL-A'),('battery','BAT-COAT-B')]:
        layout=simulate(agent.records,domain,cause,6)['layout']
        hotspots=[s for s in layout['stations'] if s['hazard_spot']['active']]
        assert len(hotspots)==1
        station=hotspots[0]
        pt=station['hazard_spot']
        assert station['x']<pt['x']<station['x']+station['w']
        assert station['y']<pt['y']<station['y']+station['h']


def test_single_section_ui_keeps_hotspot_and_graph_renderers():
    from pathlib import Path
    html=(Path(__file__).resolve().parents[1]/'static'/'index.html').read_text(encoding='utf-8')
    assert 'COMPACT 2-ROW LAYOUT' in html
    assert 'function renderFloorPlan(d)' in html
    assert 'function showHazardDetails(stageId)' in html
    assert 'function renderTrendCharts(d,' in html
    assert 'class="sim-track"' in html
