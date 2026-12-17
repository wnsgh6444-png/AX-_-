"""Build explicitly parameterized synthetic incidents, not field observations."""
import json
from pathlib import Path
from agent.process_sim import CAUSE_LOCATION

# Mode and severity are case-specific assumptions; these are NOT measured industry data.
MODES = {
 'LUB-BLEND-A':('quality_hold','high'), 'LUB-BLEND-B':('quality_hold','low'),
 'LUB-FILTER-A':('intermittent','medium'), 'LUB-FILTER-B':('derate','medium'),
 'LUB-FILL-A':('microstop','medium'), 'LUB-FILL-B':('intermittent','low'),
 'LUB-TANK-A':('quality_hold','high'), 'LUB-TANK-B':('quality_hold','high'),
 'LUB-PUMP-A':('derate','medium'), 'LUB-PUMP-B':('intermittent','medium'),
 'LUB-COLOR-A':('quality_hold','medium'), 'LUB-COLOR-B':('quality_hold','low'),
 'LUB-XMIX-C':('intermittent','medium'), 'LUB-XHEAT-C':('derate','medium'),
 'LUB-XSTORE-C':('quality_hold','high'), 'LUB-XTRANS-C':('intermittent','medium'),
 'LUB-XDOSE-C':('quality_hold','medium'), 'LUB-XFILT-C':('derate','low'),
 'LUB-XFILL-C':('microstop','medium'), 'LUB-XQC-C':('quality_hold','low'),
 'BAT-COAT-A':('derate','high'), 'BAT-COAT-B':('intermittent','medium'),
 'BAT-DRY-A':('quality_hold','high'), 'BAT-DRY-B':('derate','medium'),
 'BAT-CAL-A':('intermittent','high'), 'BAT-CAL-B':('quality_hold','medium'),
 'BAT-WELD-A':('microstop','medium'), 'BAT-WELD-B':('quality_hold','medium'),
 'BAT-FORM-A':('intermittent','high'), 'BAT-FORM-B':('quality_hold','high'),
 'BAT-ROOM-A':('hard_stop','high'), 'BAT-ROOM-B':('quality_hold','high'),
 'BAT-XMIX-C':('quality_hold','medium'), 'BAT-XCOAT-C':('intermittent','medium'),
 'BAT-XDRY-C':('quality_hold','high'), 'BAT-XCAL-C':('derate','medium'),
 'BAT-XSLIT-C':('microstop','medium'), 'BAT-XROOM-C':('hard_stop','high'),
 'BAT-XELEC-C':('quality_hold','high'), 'BAT-XINSP-C':('derate','low'),
}
assert set(MODES)==set(CAUSE_LOCATION)
scenarios={}
for idx,cause in enumerate(CAUSE_LOCATION):
    mode,severity=MODES[cause]
    domain='lubricants' if cause.startswith('LUB') else 'battery'
    # Distinct timing and loss parameters by cause, deterministic & inspectable.
    onset_tick=2+(idx*7+3)%9 # 2..10
    detection_lag=10+(idx*5)%28
    baseline_diag=30+(idx*13)%80
    agent_diag=max(12,baseline_diag - (14 + (idx*9)%36))
    approval_delay=12+(idx*7)%30
    parts_wait=10+(idx*11)%96
    repair=22+(idx*17)%100
    restart=8+(idx*3)%18
    if mode in ('quality_hold','hard_stop'):
        parts_wait+=14
    if severity=='high':
        repair+=24
    if severity=='low':
        approval_delay=max(7,approval_delay-4)
    params={
        'cause_id':cause,'domain':domain,'stage_id':CAUSE_LOCATION[cause][0],
        'failure_mode':mode,'severity':severity,
        'onset_min':onset_tick*24, 'detection_lag_min':detection_lag,
        'baseline_diagnosis_min':baseline_diag,'assisted_diagnosis_min':agent_diag,
        'approval_delay_min':approval_delay,'parts_wait_min':parts_wait,
        'repair_min':repair,'restart_min':restart,
        'speed_loss_pct': 6+(idx*17)%29,
        'reject_rate_pct':round((0.4+(idx*7)%33/10)* (1.7 if mode=='quality_hold' else 1.0),1),
        'intermittent_period_min':6+(idx*3)%13,
        'intermittent_stopped_min':2+(idx*5)%5,
        'background_stop_cycle_min':79+(idx*11)%41,
        'background_stop_duration_min':1+(idx%2),
        'assumption_id':f'MOCK-RISK-{idx+1:02d}',
        'synthetic':True,
        'estimated_from_field_data':False,
    }
    # High risk inspections may have a mandatory hold and spare delays which diagnosis cannot shorten.
    if mode=='hard_stop':
        params['approval_delay_min']+=35
    scenarios[cause]=params
out=Path(__file__).with_name('risk_profiles_v10.json')
out.write_text(json.dumps({'version':'10.0','time_horizon_min':480,'tick_interval_min':24,'source':'synthetic domain-informed what-if assumptions','scenarios':scenarios},ensure_ascii=False,indent=2),encoding='utf-8')
print(len(scenarios),out)
