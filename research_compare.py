"""Offline controlled study CLI. No network, no external LLM, no physical control.
Usage:
    python research_compare.py --mock
    python research_compare.py --input data/private_approved_study.json --out results.json
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
from agent.research_eval import BenchmarkRequest,evaluate_benchmark,load_mock_benchmark


def main():
    parser=argparse.ArgumentParser(description='JH CP independent retrieval vs cause ranking study')
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--mock',action='store_true',help='Run isolated toy sample; not plant validation')
    choice.add_argument('--input',type=Path,help='Approved locally stored reference + cases JSON')
    parser.add_argument('--out',type=Path,help='Optional output report JSON')
    args=parser.parse_args()
    if args.mock:req=load_mock_benchmark()
    else:req=BenchmarkRequest.model_validate_json(args.input.read_text(encoding='utf-8-sig'))
    result=evaluate_benchmark(req)
    contents=json.dumps(result,ensure_ascii=False,indent=2)
    if args.out:
        args.out.write_text(contents,encoding='utf-8')
        print('Report saved:',args.out)
    else:
        print(contents)

if __name__=='__main__':main()
