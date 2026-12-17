"""Synthetic, inspectable shift-loss model for 40 failure events.

NOT a calibrated plant model. Public sources ground failure categories only, never
numeric ranges. No safety thresholds, predictive probabilities or autonomous action.
Counterfactual retains approval, parts, repair, and restart delays unchanged.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import json

SHIFT_MINUTES=480
TICK_MINUTES=24
PLAN={'lubricants':{'target':4800,'unit':'L','line':'Lube Line-A','shift':'8h planned shift'},
      'battery':{'target':36000,'unit':'cells','line':'Battery Line-01','shift':'8h planned shift'}}

@lru_cache(maxsize=1)
def all_profiles():
    p=Path(__file__).resolve().parents[1]/'data'/'risk_profiles_v10.json'
    return json.loads(p.read_text(encoding='utf-8'))['scenarios']

def profile(cause_id:str)->dict:
    p=all_profiles().get(cause_id)
    if not p: raise ValueError('리스크 프로파일이 없는 시나리오입니다')
    return p

def phases(p:dict, assisted:bool=False)->dict:
    onset=p['onset_min']
    detected=onset+p['detection_lag_min']
    diagnosis=p['assisted_diagnosis_min'] if assisted else p['baseline_diagnosis_min']
    decided=detected+diagnosis
    approved=decided+p['approval_delay_min']
    parts_ready=approved+p['parts_wait_min']
    repair_done=parts_ready+p['repair_min']
    recovered=repair_done+p['restart_min']
    return {'onset_min':onset,'detection_min':detected,'diagnosis_done_min':decided,
            'approval_min':approved,'parts_ready_min':parts_ready,
            'repair_done_min':repair_done,'recovered_min':recovered}

def _minute(p:dict,minute:int,assisted:bool,tl:dict)->dict:
    onset,detected,recovered=tl['onset_min'],tl['detection_min'],tl['recovered_min']
    # Non-fault background microstoppages appear in both comparison arms identically.
    if minute % p['background_stop_cycle_min'] < p['background_stop_duration_min']:
        return {'running':False,'reason':'기본 소정지','speed':0.,'reject':0.}
    if minute < onset:
        return {'running':True,'reason':None,'speed':1.,'reject':0.008}
    if minute >= recovered:
        return {'running':True,'reason':None,'speed':0.97 if minute<recovered+24 else 1.,
                'reject':0.012 if minute<recovered+24 else 0.008}
    mode=p['failure_mode']; severity=p['severity']
    reject=min(0.35,p['reject_rate_pct']/100.0)
    speed=max(0.30,1-p['speed_loss_pct']/100.)
    # Detect -> containment/review may interrupt the process independent of repair outcome.
    if mode in ('hard_stop','quality_hold') and minute >= detected:
        reason='품질 격리/검사' if mode=='quality_hold' else '설비 고장 정지'
        return {'running':False,'reason':reason,'speed':0.,'reject':0.}
    if mode=='intermittent' and minute>=detected:
        if (minute-detected)%p['intermittent_period_min'] < p['intermittent_stopped_min']:
            return {'running':False,'reason':'반복 소정지','speed':0.,'reject':0.}
    if mode=='microstop' and minute>=detected:
        if (minute-detected)%max(4,p['intermittent_period_min']-3)<max(1,p['intermittent_stopped_min']-1):
            return {'running':False,'reason':'반복 소정지','speed':0.,'reject':0.}
    if mode=='derate' and minute>=detected:
        if (minute-detected)%47 < (2 if severity=='high' else 1):
            return {'running':False,'reason':'감속 운전 중 소정지','speed':0.,'reject':0.}
    if mode=='quality_hold':
        speed=min(speed,0.87)
    return {'running':True,'reason':None,'speed':speed,'reject':reject}

def series_for_profile(p:dict,assisted:bool=False)->list[dict]:
    """Cumulative planned-shift metrics for each tick, and current 24-min interval metrics.

    Availability = run_minutes / elapsed_planned_minutes.
    Performance = manufactured_qty / theoretical_qty_at_run_minutes.
    Quality = good_qty / manufactured_qty. OEE=A*P*Q.
    """
    tl=phases(p,assisted=assisted)
    plan=PLAN[p['domain']]; capacity_per_min=plan['target']/SHIFT_MINUTES
    results=[]; prev_a=None; run=0; qty=0.; good=0.; losses={}
    statuses=[]
    results.append({'tick':0,'time_seconds':0,'shift_elapsed_min':0,
       'utilization_pct':100.,'downtime_pct':0.,
       'interval_utilization_pct':100.,'interval_downtime_pct':0.,
       'performance_pct':100.,'quality_pct':99.2,'oee_pct':99.2,
       'throughput_per_hour':round(capacity_per_min*60,1),'variability_pct':0.,
       'cumulative_downtime_min':0,'cumulative_run_min':0,
       'cumulative_output_units':0.,'cumulative_good_units':0.,
       'downtime_reason_minutes':{}})
    for minute in range(SHIFT_MINUTES):
        result=_minute(p,minute,assisted,tl)
        statuses.append(result)
        if result['running']:
            run+=1
            produced=capacity_per_min*result['speed']
            qty+=produced
            good+=produced*(1-result['reject'])
        else:
            reason=result['reason'] or '기타 정지'
            losses[reason]=losses.get(reason,0)+1
        if (minute+1)%TICK_MINUTES!=0:
            continue
        tick=(minute+1)//TICK_MINUTES
        elapsed=tick*TICK_MINUTES
        lookback=statuses[-TICK_MINUTES:]
        interval_run=sum(1 for s in lookback if s['running'])
        interval_qty=sum(capacity_per_min*s['speed'] for s in lookback if s['running'])
        avail=round(run/elapsed*100,1)
        interval_avail=round(interval_run/TICK_MINUTES*100,1)
        perf=round((qty/(run*capacity_per_min)*100) if run else 0.,1)
        qual=round((good/qty*100) if qty else 0.,1)
        oee=round(avail*perf*qual/10000,1)
        variability=0. if prev_a is None else round(avail-prev_a,1)
        prev_a=avail
        results.append({
            'tick':tick,'time_seconds':tick*5,'shift_elapsed_min':elapsed,
            'utilization_pct':avail,'downtime_pct':round(100-avail,1),
            'interval_utilization_pct':interval_avail,
            'interval_downtime_pct':round(100-interval_avail,1),
            'performance_pct':perf,'quality_pct':qual,'oee_pct':oee,
            'throughput_per_hour':round(interval_qty/TICK_MINUTES*60,1),
            'variability_pct':variability,
            'cumulative_downtime_min':elapsed-run,'cumulative_run_min':run,
            'cumulative_output_units':round(qty,1),'cumulative_good_units':round(good,1),
            'downtime_reason_minutes':dict(losses),
        })
    return results

@lru_cache(maxsize=128)
def build_profile_timeseries(cause_id:str)->dict:
    p=profile(cause_id)
    return {'profile':p,'phases_baseline':phases(p,False),'phases_whatif':phases(p,True),
            'baseline':series_for_profile(p,False),
            'agent_assisted':series_for_profile(p,True)}
