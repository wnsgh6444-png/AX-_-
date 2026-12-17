"""Deterministic synthetic throughput visualization; not a digital twin or plant SCADA.
Manufacturing sequence inspired by public process descriptions, not plant-specific SOPs.
Root-cause scenarios and diagnosis text come solely from local synthetic SourceRecord.
"""
from __future__ import annotations
from typing import Iterable
from pathlib import Path
import json
from .models import SourceRecord
from .risk_model import all_profiles, profile, build_profile_timeseries, PLAN

PROCESS_REFERENCES = {
 'lubricants': [
   {'title':'Yokogawa — Lubricant Manufacturing Plant Overview','url':'https://web-material3.yokogawa.com/cb3c8c8bf1dbd4117fd79250ed83c1ff2a5ba8ae.kr.pdf','note':'원료 저장 → 배합/혼합 → 공정 → 포장/출하의 플랜트 개요 레이아웃'},
   {'title':'Pennine Lubricants — Manufacturing process','url':'https://www.penninelubricants.co.uk/about-us/manufacturing-process/','note':'배합, 가열, 첨가제 투입, 혼합, 배치별 시험 후 충전'},
   {'title':'UNIDO — Lubricating grease process flow diagram','url':'https://www.unido.org/publications/ot/9655652/pdf','note':'저장, 계량, 혼합, 가열/냉각, 여과, 탈포, 충전 설비 예시'},
 ],
 'battery': [
   {'title':'VDMA — Production Process of a Lithium-Ion Battery Cell','url':'https://vdma.eu/documents/34570/35405938/Production_Process_of_a_Lithium-Ion_Battery_Cell_2026.pdf/72b475da-b7c6-3b59-1405-236ef0e9efeb?filename=Production_Process_of_a_Lithium-Ion_Battery_Cell_2026.pdf','note':'혼합, 코팅, 건조, 압연, 슬리팅, 조립, 전해액 주입, 화성, 검사 공정'},
   {'title':'Fraunhofer FFB — Battery cell manufacturing overview','url':'https://www.ffb.fraunhofer.de/content/dam/ipt/forschungsfertigung-batteriezelle/Dokumente/Whitepaper_The%20Power%20of%20Digitalization%20in%20Battery%20Cell%20Manufacturing.pdf','note':'전극 생산 → 셀 조립 → 셀 마감의 대표 흐름'},
   {'title':'Fraunhofer FFB — Modular production line layout / ramp-up whitepaper','url':'https://www.ffb.fraunhofer.de/content/dam/ipt/forschungsfertigung-batteriezelle/Bilder/presse-medien/whitepaper-ramp-up/Whitepaper_Mastering%20Ramp-up%20of%20Battery%20Production.pdf?trk=article-ssr-frontend-pulse_x-social-details_comments-action_comment-text','note':'모듈형 생산라인의 평면 배치 및 공정별 결함 리스크 예시'},
 ],
}

# Station cards show representative end-to-end production; upstream utility and
# dry-room support are simplified as in-line cards solely for a readable mock-up.
STATIONS = {
 'lubricants': [
  ('storage','01','원료 저장','베이스오일 / 첨가제','탱크·수분 유입'),
  ('transfer','02','원료 이송','펌프 / 흡입라인','흡입 스트레이너'),
  ('dosing','03','원료 계량','레시피 / 계량기','투입비율·계량'),
  ('blending','04','가열·혼합','혼합기 / 교반기','온도·균질도'),
  ('lab','05','품질 시험','점도 / 색상 / 샘플링','시험편차·교차오염'),
  ('filtration','06','정밀 여과','필터 / 차압','필터·유동성'),
  ('finished','07','완제품 저장','완제품 탱크','보관·이송'),
  ('filling','08','충전·포장','충전기 / 유량계','계량·기포'),
 ],
 'battery': [
  ('mixing','01','슬러리 혼합','활물질 / 바인더','혼합 균질도'),
  ('coating','02','전극 코팅','슬롯다이 / 웹','유량·장력'),
  ('drying','03','전극 건조','건조로 / 배기','온도·체류시간'),
  ('calendering','04','압연','롤 갭 / 면밀도','롤 갭·두께'),
  ('slitting','05','슬리팅','절단 / 권취','절단 버 / 분진'),
  ('dryroom','06','건조실·조립','제습 / 드라이룸','습도·외기 유입'),
  ('welding','07','탭 용접','탭 정렬 / 용접','정렬·접합 품질'),
  ('electrolyte','08','전해액 주입','주입 / 봉지','전해액·화재'),
  ('formation','09','화성','초기 충·방전','접점·셀 상태'),
  ('inspection','10','최종 검사','성능 / 안전 검사','셀 품질'),
 ],
}

# Balanced, compact two-row serpentine floorplan (not an as-built plan).
# 1200x500 fits each whole production path into one responsive map section.
def _compact_stage_layout(domain: str) -> dict:
    ids = [stage[0] for stage in STATIONS[domain]]
    n_cols = len(ids) // 2
    assert len(ids) == 2 * n_cols
    width, height = 1200, 500
    margin, gap = (32, 59) if domain == 'lubricants' else (25, 36)
    box_w = (width - 2 * margin - (n_cols - 1) * gap) / n_cols
    box_h = 158
    y_top, y_bottom = 87, 321
    icons = {
        'storage':'tank', 'transfer':'pump', 'dosing':'scale', 'blending':'mixer',
        'lab':'lab', 'filtration':'filter', 'finished':'tank', 'filling':'filler',
        'mixing':'mixing', 'coating':'coating', 'drying':'oven',
        'calendering':'rollers', 'slitting':'slitter', 'dryroom':'room',
        'welding':'welder', 'electrolyte':'droplet', 'formation':'rack',
        'inspection':'check',
    }
    stations = {}
    for idx, sid in enumerate(ids):
        row = 0 if idx < n_cols else 1
        col = idx if row == 0 else (2 * n_cols - 1 - idx)
        stations[sid] = {
            'x': round(margin + col * (box_w + gap), 1),
            'y': y_top if row == 0 else y_bottom,
            'w': round(box_w, 1), 'h': box_h,
            'icon': icons[sid],
            'row': row, 'col': col,
        }
    if domain == 'lubricants':
        top_label, bottom_label = '01   원료 저장 · 이송 · 배합', '02   품질 관리 · 여과 · 충전'
    else:
        top_label, bottom_label = '01   전극 제조  /  ELECTRODE PRODUCTION', '02   셀 조립 · 화성 · 검사  /  CELL PRODUCTION'
    return {
        'canvas': {'width': width, 'height': height},
        'areas': [
            {'id':'zone-top','label':top_label,'x':15,'y':28,'w':1170,'h':240,'fill':'#fff5f6'},
            {'id':'zone-bottom','label':bottom_label,'x':15,'y':275,'w':1170,'h':215,'fill':'#fff8f8'},
        ],
        'route': ids, 'stations': stations,
        'layout_type': 'two_row_serpentine',
        'route_label': '1행 좌→우 · 2행 우→좌',
    }


STAGE_LAYOUTS = {
    domain: _compact_stage_layout(domain)
    for domain in ('lubricants','battery')
}

CAUSE_LOCATION = {
 'LUB-BLEND-A':('dosing','원료 계량기 / 투입량 로그'),
 'LUB-BLEND-B':('lab','점도 시험기 / 시험 온도 보정'),
 'LUB-FILTER-A':('filtration','필터 하우징 / 차압 계측부'),
 'LUB-FILTER-B':('filtration','여과 유로 / 유체 온도'),
 'LUB-FILL-A':('filling','충전 계량기 / 로드셀'),
 'LUB-FILL-B':('filling','충전 노즐 / 유로 기포'),
 'LUB-TANK-A':('storage','저장탱크 상부 / 외기·응축 유입부'),
 'LUB-TANK-B':('storage','저장탱크 / 세정 후 잔류수'),
 'LUB-PUMP-A':('transfer','펌프 흡입 스트레이너'),
 'LUB-PUMP-B':('transfer','펌프 흡입부 / 탱크 수위'),
 'LUB-COLOR-A':('lab','QC 샘플 / 원료 배치'),
 'LUB-COLOR-B':('lab','시험 샘플 / 제품 전환 잔류물'),
 'BAT-COAT-A':('coating','슬롯다이 공급라인 / 공급압'),
 'BAT-COAT-B':('coating','코터 웹 텐션 제어부'),
 'BAT-DRY-A':('drying','건조로 존별 온도 계측부'),
 'BAT-DRY-B':('drying','건조로 컨베이어 / 웹 속도'),
 'BAT-CAL-A':('calendering','압연 롤 갭 제어부'),
 'BAT-CAL-B':('calendering','압연 유입 전극 / 코팅 두께'),
 'BAT-WELD-A':('welding','탭 용접 헤드 / 정렬부'),
 'BAT-WELD-B':('welding','탭 표면 / 접합부'),
 'BAT-FORM-A':('formation','화성 랙 / 채널 접점'),
 'BAT-FORM-B':('formation','화성 LOT / 셀 내부저항'),
 'BAT-ROOM-A':('dryroom','드라이룸 제습기 / 공조'),
 'BAT-ROOM-B':('dryroom','드라이룸 출입문 / 외기 유입부'),

 # External research-guided *types*; these individual cases are synthetic.
 'LUB-XMIX-C':('blending','교반기 구동부 / 진동 점검 위치'),
 'LUB-XHEAT-C':('blending','블렌딩 열교환기 / 열전달 구간'),
 'LUB-XSTORE-C':('storage','원료 탱크 / 입고 여과·시료 채취부'),
 'LUB-XTRANS-C':('transfer','이송펌프 흡입측 / 공기 유입 가능 구간'),
 'LUB-XDOSE-C':('dosing','첨가제 계량 센서 / 계량 이력'),
 'LUB-XFILT-C':('filtration','정밀 필터 / 차압 센서'),
 'LUB-XFILL-C':('filling','충전 컨베이어 / 이송 기구'),
 'LUB-XQC-C':('lab','QC 시료 채취부 / 시료 용기'),
 'BAT-XMIX-C':('mixing','슬러리 믹서 / 분산 상태'),
 'BAT-XCOAT-C':('coating','코터 공급부 / 기포·탈포 점검 위치'),
 'BAT-XDRY-C':('drying','건조로 온도 프로파일 / 웹 구간'),
 'BAT-XCAL-C':('calendering','압연 롤 표면·정렬 점검 위치'),
 'BAT-XSLIT-C':('slitting','슬리터 블레이드 / 절단부'),
 'BAT-XROOM-C':('dryroom','건조실 제습 공조 / 상태 계측부'),
 'BAT-XELEC-C':('electrolyte','전해액 충진 계량부'),
 'BAT-XINSP-C':('inspection','AOI 영상광학계 / 조명부'),
}

# Contextual public references are background reading, never plant-validated trouble evidence.
_ref_path=Path(__file__).resolve().parents[1]/'data'/'research_scenario_sources.json'
PUBLIC_SCENARIO_REFERENCES=json.loads(_ref_path.read_text(encoding='utf-8')) if _ref_path.exists() else {}

GENERAL_HAZARDS = {
 'lubricants': '누출·회전설비·가열부·미끄러짐·품질 이탈 여부를 승인 SOP 기준으로 검토',
 'battery': '화학물질·가연성 전해액·전기 에너지·회전부 및 열폭주 위험을 공정별 승인 SOP로 검토',
}


def _representatives(records: Iterable[SourceRecord], domain: str) -> dict[str, SourceRecord]:
    out: dict[str, SourceRecord] = {}
    for record in records:
        if record.domain == domain and record.verification == 'synthetic' and record.cause_id in CAUSE_LOCATION:
            out.setdefault(record.cause_id, record)
    return out


def _station_name(domain: str, stage_id: str) -> str:
    return next(s[2] for s in STATIONS[domain] if s[0] == stage_id)


def _build_state(domain: str, stage_id: str, tick: int, *, agent_mode: bool, cause_id: str) -> dict:
    """Deterministic scenario-specific state. No measured plant telemetry."""
    history=build_profile_timeseries(cause_id)
    point=history['agent_assisted' if agent_mode else 'baseline'][tick]
    p=history['profile']
    phase=history['phases_whatif' if agent_mode else 'phases_baseline']
    elapsed=point['shift_elapsed_min']
    active=elapsed >= p['onset_min'] and elapsed < phase['recovered_min']
    nodes=[]
    n=len(STATIONS[domain])
    for i,(sid,num,name,equipment,focus) in enumerate(STATIONS[domain]):
        fault=sid==stage_id
        baseline_percent=round(min(98.5,96.5+(i%4)*.45),1)
        availability=point['interval_utilization_pct'] if fault else baseline_percent
        qty=point['throughput_per_hour'] if fault else round(PLAN[domain]['target']/8 * (0.99-i%3*.005),1)
        nodes.append({'id':sid,'number':num,'name':name,'equipment':equipment,'focus':focus,
          'throughput_per_hour':qty,'nominal_per_hour':PLAN[domain]['target']/8,
          'utilization_pct':availability,'downtime_pct':round(100-availability,1),
          'queue_units':(3+i%4)+(int((100-availability)/8) if fault else 0),
          'anomaly':fault,'bottleneck':False,'state':'warning' if fault and active else 'normal'})
    # Show known cause location as bottleneck focus even if its throughput recovered.
    bottleneck=next(n for n in nodes if n['id']==stage_id)
    bottleneck['bottleneck']=True
    return {'stages':nodes,'bottleneck':bottleneck,
      'line_utilization_pct':point['utilization_pct'],'line_downtime_pct':point['downtime_pct'],
      'line_throughput_per_hour':point['throughput_per_hour'],
      'point':point,'timeline':phase}


def _layout_payload(domain: str, stages: list[dict], hazard_stage_id: str) -> dict:
    cfg = STAGE_LAYOUTS[domain]
    stage_map = {s['id']: s for s in stages}
    stations = []
    for stage_id, coords in cfg['stations'].items():
        stage = stage_map[stage_id]
        spot_x = coords['x'] + coords['w'] - 16
        spot_y = coords['y'] + 16
        stations.append({
            'id': stage_id,
            'x': coords['x'], 'y': coords['y'], 'w': coords['w'], 'h': coords['h'],
            'icon': coords['icon'],
            'number': stage['number'], 'name': stage['name'], 'equipment': stage['equipment'],
            'utilization_pct': stage['utilization_pct'], 'throughput_per_hour': stage['throughput_per_hour'],
            'queue_units': stage['queue_units'], 'bottleneck': stage['bottleneck'],
            'anomaly': stage['anomaly'],
            'hazard_spot': {'x': spot_x, 'y': spot_y, 'active': stage_id == hazard_stage_id},
        })
    route = cfg['route']
    routes = []
    for idx, stage_id in enumerate(route[:-1]):
        next_id = route[idx + 1]
        a, b = cfg['stations'][stage_id], cfg['stations'][next_id]
        if a['row'] == b['row']:
            if b['col'] > a['col']:
                x1, x2 = a['x'] + a['w'] + 6, b['x'] - 8
            else:
                x1, x2 = a['x'] - 6, b['x'] + b['w'] + 8
            y1 = y2 = a['y'] + a['h'] / 2
            points = [(x1, y1), (x2, y2)]
        else:
            # Turn down inside the inter-row aisle, never through a station.
            x1 = a['x'] + a['w'] / 2
            x2 = b['x'] + b['w'] / 2
            y1, y2 = a['y'] + a['h'] + 5, b['y'] - 8
            middle = (y1 + y2) / 2
            points = [(x1, y1), (x1, middle), (x2, middle), (x2, y2)]
        routes.append({
            'from': stage_id, 'to': next_id,
            'points': [{'x': round(x, 1), 'y': round(y, 1)} for x,y in points],
        })
    return {'canvas': cfg['canvas'], 'areas': cfg['areas'], 'stations': stations, 'routes': routes, 'layout_type': cfg['layout_type'], 'route_label': cfg['route_label']}


def _trend_payload(domain: str, stage_id: str, cause_id: str) -> dict:
    data=build_profile_timeseries(cause_id)
    return {'baseline':data['baseline'],'agent_assisted':data['agent_assisted']}


def _production_profile(domain: str, src: SourceRecord, current_base: dict, current_agent: dict, tick: int) -> dict:
    p=profile(src.cause_id)
    target=PLAN[domain]['target']; unit=PLAN[domain]['unit']
    base=current_base; assist=current_agent
    return {'scenario_basis':'세분화된 위험 모드·운전/정비 일정 기반 합성 생산 시나리오',
       'product_name':src.product_grade or ('윤활유 배치' if domain=='lubricants' else '배터리 셀'),
       'line_name':PLAN[domain]['line'],'work_order':'WO-MOCK-'+src.cause_id,
       'lot_id':'LOT-MOCK-'+src.cause_id,'shift':PLAN[domain]['shift'],
       'uom':unit+'/8h','planned_output_per_shift':target,
       'actual_output_per_shift':int(base['cumulative_output_units']),
       'projected_output_per_shift_after_agent':int(assist['cumulative_output_units']),
       'cumulative_good_output':int(base['cumulative_good_units']),
       'cumulative_good_output_whatif':int(assist['cumulative_good_units']),
       'elapsed_planned_minutes':base['shift_elapsed_min'],
       'utilization_pct':base['utilization_pct'],'downtime_pct':base['downtime_pct'],
       'agent_projected_utilization_pct':assist['utilization_pct'],
       'agent_projected_downtime_pct':assist['downtime_pct'],
       'performance_pct':base['performance_pct'],'quality_pct':base['quality_pct'],
       'oee_pct':base['oee_pct'],'agent_oee_whatif_pct':assist['oee_pct'],
       'downtime_minutes':base['cumulative_downtime_min'],
       'agent_downtime_minutes_whatif':assist['cumulative_downtime_min'],
       'downtime_reason_minutes':base['downtime_reason_minutes'],
       'risk_mode':p['failure_mode'],'risk_severity':p['severity'],
       'note':'생산량은 현재까지 누적 / 계획값은 8시간 전체 목표. OEE·가동율 모두 순수 합성 가정입니다.'}


def list_scenarios(records: list[SourceRecord], domain: str) -> dict:
    if domain not in STATIONS:
        raise ValueError('알 수 없는 사업 카테고리')
    scenarios = _representatives(records, domain)
    return {
        'domain': domain,
        'scenarios': [
            {
                'cause_id': cid,
                'risk_mode':profile(cid)['failure_mode'], 'risk_severity':profile(cid)['severity'],
                'cause': r.cause,
                'background_reference': PUBLIC_SCENARIO_REFERENCES.get(cid),
                'alarm': r.alarm,
                'equipment': r.equipment,
                'location': CAUSE_LOCATION[cid][1],
                'stage_id': CAUSE_LOCATION[cid][0],
                'stage_name': _station_name(domain, CAUSE_LOCATION[cid][0]),
                'example_input': {
                    'domain': r.domain,
                    'equipment': r.equipment,
                    'configuration': r.configuration,
                    'process': r.process,
                    'alarm': r.alarm,
                    'symptom': r.symptom,
                    'conditions': r.conditions,
                    'quality': r.quality,
                    'observations': r.observations,
                    'context_tags': r.context_tags,
                    'measurements': r.measurements,
                    'product_grade': r.product_grade,
                },
            }
            for cid, r in scenarios.items()
        ],
        'references': PROCESS_REFERENCES[domain],
        'layout_basis': '공개 제조공정 개요·플랜트 레이아웃을 바탕으로 단순화한 연구용 평면 배치도',
        'disclaimer': '공정 순서는 공개 자료에 기반한 단순화 예시. 이상·병목·측정값·원인/조치는 100% 합성 Mock 시뮬레이션.',
    }


def _maintenance_feedback(source: SourceRecord, tick: int, history: dict, risk_data: dict) -> dict:
    """Recommendation only, and diagnosis-time WHAT-IF projection."""
    p=risk_data['profile']
    base=history['baseline'][tick]; projected=history['agent_assisted'][tick]
    phase=risk_data['phases_baseline']; hypothetical=risk_data['phases_whatif']
    elapsed=base['shift_elapsed_min']
    if elapsed<p['onset_min']:
        status='정상 운전 구간'
    elif elapsed<phase['detection_min']:
        status='리스크 노출 · 감지 대기'
    elif elapsed<phase['diagnosis_done_min']:
        status='원인 진단 중'
    elif elapsed<phase['recovered_min']:
        status='승인·부품대기·수리·재가동 중'
    else:
        status='가상 복구 후 운전'
    due=max(0,round(projected['utilization_pct']-base['utilization_pct'],1))
    return {'is_mock':True,'phase':status,'approved':False,'auto_executed':False,
      'risk_context':source.risk_level,'cause_id':source.cause_id,
      'proposed_check':source.checks[0] if source.checks else '점검 자료 확보 필요',
      'proposed_follow_up':source.actions[0] if source.actions else '승인 절차 검토 필요',
      'review_required':True,'agent_recommendation_status':'AI 진단 시간 단축만 가정 · 조치 자동 실행 없음',
      'baseline_downtime_pct':base['downtime_pct'],'projected_downtime_pct':projected['downtime_pct'],
      'projected_downtime_reduction_pct_points':due,'projected_uptime_gain_pct_points':due,
      'diagnosis_minutes_baseline':p['baseline_diagnosis_min'],
      'diagnosis_minutes_with_agent_hypothesis':p['assisted_diagnosis_min'],
      'repair_minutes_unchanged':p['repair_min'],
      'parts_wait_minutes_unchanged':p['parts_wait_min'],
      'recovery_min_baseline':phase['recovered_min'],
      'recovery_min_whatif':hypothetical['recovered_min'],
      'events':[
         {'tick':min(20,p['onset_min']//24),'label':'가상 리스크 발생','status':'scenario'},
         {'tick':min(20,phase['detection_min']//24),'label':'Alarm·운전정보 확인','status':'scenario'},
         {'tick':min(20,hypothetical['diagnosis_done_min']//24),'label':'Agent 사용 시 진단 완료 가정','status':'scenario'},
         {'tick':min(20,phase['recovered_min']//24),'label':'대기·정비·재가동 완료(기준선)','status':'scenario'},
      ],
      'disclaimer':'고장원인 분석시간만 조건부 단축. 부품대기·안전승인·수리시간은 동일하며 승인/조치 자동 실행 없음. 모든 지표는 Mock.'}


def simulate(records: list[SourceRecord], domain: str, cause_id: str, tick: int = 6) -> dict:
    if domain not in STATIONS:
        raise ValueError('알 수 없는 사업 카테고리')
    if not 0 <= tick <= 20:
        raise ValueError('tick은 0~20 사이여야 합니다')
    examples = _representatives(records, domain)
    if cause_id not in examples:
        raise ValueError('이 사업에 없는 시나리오 ID 또는 검증되지 않은 데이터')
    src = examples[cause_id]
    stage_id, location = CAUSE_LOCATION[cause_id]
    baseline = _build_state(domain, stage_id, tick, agent_mode=False, cause_id=cause_id)
    agent_view = _build_state(domain, stage_id, tick, agent_mode=True, cause_id=cause_id)
    citations = [
        {'source_id': r.id, 'title': r.title, 'verification': r.verification, 'source': r.source}
        for r in records if r.domain == domain and r.cause_id == cause_id and r.verification == 'synthetic'
    ]
    hazard = {
        'stage_id': stage_id,
        'stage_name': _station_name(domain, stage_id),
        'location': location,
        'cause_id': cause_id,
        'cause': src.cause,
        'alarm': src.alarm,
        'symptom': src.symptom,
        'risk_level': src.risk_level,
        'hazard': GENERAL_HAZARDS[domain],
        'analysis_result': src.evidence or ['원인 판단 근거 없음'],
        'checks': src.checks or ['승인된 자료 기반 확인 필요'],
        'resolution': src.actions or ['승인된 작업 표준 및 담당자 확인 필요'],
        'safety': src.safety,
        'sources': citations,
        'background_reference': PUBLIC_SCENARIO_REFERENCES.get(cause_id),
        'expected_agent_effect': [
            '이상 원인 후보와 점검 순서를 조기에 제시해 불필요한 확인 루프를 줄이는 가정',
            '승인된 점검·조치가 반영되면 병목 단계의 가상 처리량과 평균 가동률이 부분 회복되는 합성 시나리오',
        ],
    }
    layout = _layout_payload(domain, baseline['stages'], stage_id)
    history = _trend_payload(domain, stage_id, cause_id)
    risk_data = build_profile_timeseries(cause_id)
    current_base = history['baseline'][tick]
    current_agent = history['agent_assisted'][tick]
    improvement = round(current_agent['utilization_pct'] - current_base['utilization_pct'], 1)
    production = _production_profile(domain, src, current_base, current_agent, tick)
    feedback = _maintenance_feedback(src, tick, history, risk_data)
    return {
        'domain': domain,
        'cause_id': cause_id,
        'tick': tick,
        'simulation_time_seconds': tick * 5,
        'is_mock': True,
        'metric_unit': '가상 L/h 또는 cells/h (사업별 단위)',
        'stages': baseline['stages'],
        'bottleneck_stage_id': baseline['bottleneck']['id'],
        'bottleneck_throughput_per_hour': baseline['bottleneck']['throughput_per_hour'],
        'hazards': [hazard],
        'layout': layout,
        'production_info': production,
        'risk_profile': risk_data['profile'],
        'risk_timeline': {'baseline': risk_data['phases_baseline'], 'whatif':risk_data['phases_whatif']},
        'risk_impact': {'mode':risk_data['profile']['failure_mode'], 'severity':risk_data['profile']['severity'],
          'downtime_reasons_min':current_base['downtime_reason_minutes'],
          'cumulative_downtime_min':current_base['cumulative_downtime_min'],
          'cumulative_downtime_whatif_min':current_agent['cumulative_downtime_min'],
          'speed_loss_assumption_pct':risk_data['profile']['speed_loss_pct'],
          'reject_rate_assumption_pct':risk_data['profile']['reject_rate_pct'],
          'reporting_basis':'8h planned shift; 24m time slices; mock intervals',
          'intervention_type':'진단시간만 단축 가정, 조치/정비 시간 동일'},
        'predictive_maintenance':feedback,
        'trend': {
            'baseline': history['baseline'],
            'agent_assisted': history['agent_assisted'],
            'current': {
                'baseline_utilization_pct': current_base['utilization_pct'],
                'baseline_variability_pct': current_base['variability_pct'],
                'baseline_throughput_per_hour': current_base['throughput_per_hour'],
                'agent_utilization_pct': current_agent['utilization_pct'],
                'agent_variability_pct': current_agent['variability_pct'],
                'agent_throughput_per_hour': current_agent['throughput_per_hour'],
                'agent_improvement_pct_points': improvement,
                'baseline_downtime_pct':round(100-current_base['utilization_pct'],1),
                'agent_downtime_pct':round(100-current_agent['utilization_pct'],1),
            },
        },
        'references': PROCESS_REFERENCES[domain],
        'warning': '현장 센서/PLC/SCADA 미연동. 수치는 비교용 합성값이며 물리 시뮬레이션·위험 허용기준·진단확정이 아닙니다. 승인된 SOP 및 담당자 판단 필수.',
    }
