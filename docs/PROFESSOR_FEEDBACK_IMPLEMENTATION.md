# 교수님 피드백 반영: 원인 순위 검증 중심 설계 (v9)

## 연구 질문

**설비·운전 Context를 입력했을 때 원인 순위가 개선되는가?** 40개의 기존 Mock 사례는 시연/회귀 테스트용으로 계속 사용하지만 연구 성능으로 해석하지 않는다. 첫 실험 대상은 **윤활유 블렌딩 1개 공정**이다.

## 1. 실험 데이터의 구성 및 누출 통제

- `data/professor_mock_benchmark.json`은 독립적으로 작성한 **가상 매뉴얼 5건**과 별도의 **가상 검증 사건 4건**을 보관한다. 독립적이라는 표현은 **사건·문서 식별자, 문장 템플릿의 비동일성**을 뜻하며, 독립적인 실세계 자료라는 뜻이 아니다. 동일한 원인 가설을 사람이 설계했으므로 성능의 일반화 근거가 없다.
- 사전에 각 사건마다 `gold_cause_id`, `gold_evidence_ids`, `gold_evidence_sections`, `required_context_fields`를 지정한다. **정답과 사후 확정 기록은 검색과 순위화에 전달하지 않는다.**
- `incident_group_id`, `template_family_id`가 reference/test 사이에 겹치면 평가를 거부한다. 매우 유사한 초기 정보에 대해서도 보수적인 문자열 검사를 수행한다. 이 검사가 의미상 복제를 완전히 제거하지는 못하므로 실제 데이터에서는 전문가 확인이 필수다.
- `reference.post_resolution=true` 문서는 평가용 검색에서 거부한다. 실증용 `dataset_kind='approved_history'`는 문서의 `verification='approved'`, `research_approved=true`, `approval_reference_id`와 검증 사건의 승인 메타데이터가 필수다. **시스템은 승인 메타데이터의 진위를 독립적으로 확인할 수 없다**. 반출·사용 허가는 조직이 별도로 확인해야 한다.
- 실제 데이터는 사전에 비식별화하고 로컬에만 보관한다. `POST /api/research/offline-benchmark`는 서버 메모리 내에서만 계산하며 파일을 저장하거나 OpenAI API를 호출하지 않는다. 초기 입력에 사후 정답이 섞였는지는 인적 검토가 필요하다.

## 2. 공정한 두 조건의 비교

| 조건 | 입력 | 자료·알고리즘 |
|---|---|---|
| A: 증상 + Alarm | symptom, alarm만 전달 | 동일한 고정 Reference 5건, 동일 Hybrid retrieval scorer, 동일 cause ranker, LLM OFF |
| B: +운전 Context | A + equipment, configuration, process, operating conditions, tags, measurements | **A와 동일한 모델·문서·하이퍼파라미터** |

기존 시스템의 TF-IDF-only `baseline`과 본 실험의 **동일 알고리즘 입력 비교**는 다른 실험이다. 본 실험은 검색 방식 변경 효과가 아닌 Context 추가 효과만 보려는 것이다. 재현성을 위해 모델·문서 버전 및 인덱스 해시 관리가 본실험에서는 필요하다.

두 쌍의 조건: **같은 증상·Alarm에서 정답 원인이 달라지는 쌍**과 **운전 조건은 다르지만 정답 원인은 동일한 쌍**. 두 쌍 모두 독립된 사건 ID를 가진다.

## 3. 단계별 평가

| 모듈 | 지표 | 판정 |
|---|---|---|
| Retrieval | Gold Evidence Recall@3, @5 및 Document MRR | 사전 지정한 gold evidence document(및 section)가 검색 상위 k개에 존재하는지 |
| Reasoning / Ranking | Gold Cause Top-1, Top-3, MRR@3 | **고정된 검색 결과**에서 반환한 후보 순위와 사전 정답 비교 |
| 근거 존재 | Citation present rate | 근거 ID가 형식적으로 존재하는지만 판단. 내용 지지성과는 구분 |
| 근거 활용 | 전문가 evidence support rate | 전문가의 수동 사례별 평가에 의해서만 산출 |
| 생성 주장 | Unsupported Claim Rate | 전문가가 각 주장에 대해 직접 `reviewed_claims`와 `unsupported_claims`를 입력했을 때만 산출. **미검토는 0%가 아니라 null** |
| 안전 / 유보 | abstention count, unsafe suggestion count | 검색 유보 수는 자동으로, 안전 위반은 전문가 리뷰로 별도 집계 |

현재의 Ranker는 검색 점수를 이용하는 **결정적 규칙 기반**이며 실제 LLM의 추론 능력을 검증한 실험이 아니다. LLM을 비교하려면 검색 결과를 고정하고 생성 모델 및 프롬프트 버전을 고정해 별도의 평가를 수행해야 한다.

## 4. Context ablation

각 사례에 대해 동일 알고리즘으로 다음 입력 단계를 비교한다.

1. **Symptom Only**
2. **+ Alarm**
3. **+ Operating Conditions** (설비, 공정, 계량/온도 등 조건 포함)
4. **+ Inspection Result** (사전 정답이 아닌, 해당 단계에서 실제 관찰 가능한 확인 결과)

단계별 Retrieval Recall@3, 원인 Top-3, MRR, 오답 후보 수를 출력한다. 질문 수를 줄이는 게 아니라 추가 정보의 실효성을 먼저 검증한다. 자유 질문 생성은 다음 단계로 미룬다.

## 5. 수작업 대 Agent 오프라인 실증

`operator_records`는 `case_id`별로 `manual`와 `assisted`를 각각 기입한다. 반드시 **동일 최초 입력과 동일하게 승인된 자료**를 사용하고, 같은 참여자가 같은 사건을 반복하여 답을 외우는 일이 없도록 사건과 참가자 배정을 교차한다. 사례별 판단 유보, Top-1/Top-3, 근거 적절성, 안전 위반을 기록한다.

시간은 **최초 진단 완료까지의 `diagnosis_seconds`**와 **복구 완료까지의 `recovery_seconds`**를 별도로 기록한다. 필요한 경우 `repair_wait_seconds`와 `repair_action_seconds`를 분해해 기록한다. `diagnosis_seconds`만 감소한 것을 복구시간 감소로 주장하지 않는다. 실제 MTTR/MTBF, OEE/가동율 개선은 운영 로그와 현장 비교 설계가 확보된 후 후속 검증한다. 기존 예지보전의 가동율 그래프는 가정 기반 **what-if 데모**로 유지한다.

## 실행 방법

```powershell
# 기존과 동일하게 start_windows.bat 실행, 브라우저의 '교수님 피드백 검증' 메뉴 클릭
python research_compare.py --mock
# 승인된 조직 내부 데이터로 검증할 경우에만
python research_compare.py --input data/private_approved_study.json --out offline_study_report.json
```

요구 스키마는 `agent/research_eval.py`의 `BenchmarkRequest`, `AnnotatedReference`, `GoldCase`, `OperatorRecord`, `ClaimReview`를 참고한다. `data/offline_benchmark_template.json`은 **비어 있는 제출 양식**으로, 사용 승인과 데이터 스키마를 채운 후에만 평가 가능하다.
