"""CLI: controlled research evaluation, never invents operator measurement times."""
import argparse,csv,json
from pathlib import Path
from agent.core import TroubleshootingAgent
from agent.evaluation import load_cases,run_experiment
from agent.models import HumanRecord,ExpertReview
p=argparse.ArgumentParser()
p.add_argument('--domain',choices=['lubricants','battery','all'],default='all')
p.add_argument('--semantic',action='store_true',help='Use a configured local embedding model')
p.add_argument('--human-csv',type=Path)
p.add_argument('--review-csv',type=Path)
p.add_argument('--out',type=Path,default=Path('evaluation_report.json'))
a=p.parse_args()
def read_csv(path,cls):
    if not path:return []
    with path.open(encoding='utf-8-sig',newline='') as f:
        return [cls.model_validate({k:v for k,v in row.items() if v is not None and v.strip()})
                for row in csv.DictReader(f)]
cases=[c for c in load_cases() if a.domain=='all' or c.input.domain==a.domain]
report=run_experiment(TroubleshootingAgent(),cases,read_csv(a.human_csv,HumanRecord),
                      read_csv(a.review_csv,ExpertReview),include_semantic=a.semantic)
a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'summary':report['summary'],'per_domain':report['per_domain']},ensure_ascii=False,indent=2))
print('saved:',a.out.resolve())
