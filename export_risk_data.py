"""Export editable case profiles, 8-hour summary and 24-minute time series.
Run at repository root: python export_risk_data.py
"""
import csv
from pathlib import Path
from agent.risk_model import all_profiles, build_profile_timeseries, PLAN

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'data'

def write_csv(filename,rows):
    if not rows: raise ValueError('empty export')
    keys=list(rows[0])
    with (OUT/filename).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=keys)
        writer.writeheader();writer.writerows(rows)
    print(filename,len(rows))

def export():
    profiles=all_profiles()
    write_csv('mock_risk_profiles_v10.csv',list(profiles.values()))
    series=[];summary=[]
    for cid,p in profiles.items():
        hist=build_profile_timeseries(cid)
        for arm in ('baseline','agent_assisted'):
            for point in hist[arm]:
                row={'cause_id':cid,'domain':p['domain'],'stage_id':p['stage_id'],
                     'failure_mode':p['failure_mode'],'severity':p['severity'],'arm':arm,
                     'data_origin':'SYNTHETIC_NOT_PLANT',
                     **{k:v for k,v in point.items() if k!='downtime_reason_minutes'}}
                for k in ('기본 소정지','품질 격리/검사','설비 고장 정지','반복 소정지','감속 운전 중 소정지'):
                    row['stop_min__'+k]=point['downtime_reason_minutes'].get(k,0)
                series.append(row)
        base=hist['baseline'][-1]; assist=hist['agent_assisted'][-1]
        summary.append({'cause_id':cid,'domain':p['domain'],'failure_mode':p['failure_mode'],'severity':p['severity'],
                        'onset_min':p['onset_min'],'diagnosis_baseline_min':p['baseline_diagnosis_min'],
                        'diagnosis_assisted_hypothesis_min':p['assisted_diagnosis_min'],
                        'approval_delay_min':p['approval_delay_min'],'parts_wait_min':p['parts_wait_min'],
                        'repair_min':p['repair_min'],
                        'baseline_downtime_min':base['cumulative_downtime_min'],
                        'whatif_downtime_min':assist['cumulative_downtime_min'],
                        'baseline_availability_pct':base['utilization_pct'],
                        'whatif_availability_pct':assist['utilization_pct'],
                        'baseline_performance_pct':base['performance_pct'],
                        'baseline_quality_pct':base['quality_pct'],
                        'baseline_oee_pct':base['oee_pct'],
                        'whatif_oee_pct':assist['oee_pct'],
                        'baseline_good_qty':base['cumulative_good_units'],
                        'whatif_good_qty':assist['cumulative_good_units'],
                        'unit':PLAN[p['domain']]['unit'],'data_origin':'SYNTHETIC_NOT_PLANT'})
    write_csv('mock_risk_timeseries_v10.csv',series)
    write_csv('mock_risk_summary_v10.csv',summary)

if __name__=='__main__':export()
