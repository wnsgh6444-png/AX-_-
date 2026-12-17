# JH CP v10 · 공정 위험별 8시간 생산 손실 Mock 시뮬레이션

**v10 핵심:** 실제 제조 위험 *유형*을 참고해 40개 사건마다 상이한 정지·감속·품질손실·진단·정비 지연 Mock 프로파일을 적용했습니다. 센서 실측이나 공장 OEE를 대체하지 않으며 자동 설비조치는 없습니다.

- Windows `start_windows.bat` 실행 시 localhost:8000 자동 브라우저 실행 유지
- 공정 시뮬레이션 선택 → 재생: 개별 리스크 시간표, 누적 가동율·비가동율·OEE, 예상 양품량·정지 사유 표시
- 리스크 비교(펼침): 동일 사업 20개 시나리오의 8시간 결과 표
- 그래프에서 기준선(가상 운영)과 Agent 사용 조건부 시나리오 비교. **진단시간만 단축 가정, 승인·부품대기·수리는 동일.**
- 윤활유 4,800 L/8h, 배터리 36,000 cells/8h는 연구자가 임의 설정한 계획량, 업계 기준 아님.
- 수정 프로파일: [`data/risk_profiles_v10.json`](data/risk_profiles_v10.json)
- 세부 산식·참고 문헌·실증 한계: [`docs/RISK_DRIVEN_PRODUCTION_MODEL_v10.md`](docs/RISK_DRIVEN_PRODUCTION_MODEL_v10.md)
- CSV 재생성: `python export_risk_data.py`

---

# JH CP v9 · 교수님 피드백 반영 원인 순위 검증

**v9의 핵심은 화면 확대가 아니라 Retrieval과 원인 Ranking 분리 평가입니다.** 기존 공정 시뮬레이션과 예지보전 가동율 그래프는 시연용 what-if 상태로 유지합니다. 40개 기존 Mock은 기능검증 용도로만 보존하고, 별도 **윤활유 블렌딩 Mock reference 5건 / 검증 사건 4건**으로 사건·근거 추적을 시험합니다.

1. ZIP 압축 해제 후 Windows `start_windows.bat` 실행 → 브라우저 자동 접속 (`http://127.0.0.1:8000`).
2. **교수님 피드백 검증** 메뉴 → **고정 자료 비교 실행**.
3. 사건별 같은 Alarm에서 Context에 따른 근거 문서 순위와 예상 원인 순위, 4단계 Ablation 확인.
4. `python research_compare.py --mock`으로 UI 없이 결과 재현 가능.
5. 실제 과거 이력은 사용 승인·비식별화 후 오프라인 JSON에서만 평가 (`/api/research/offline-benchmark`).

[교수님 피드백 반영 설계·평가 기준](docs/PROFESSOR_FEEDBACK_IMPLEMENTATION.md)

**주의:** 독립 가상 Mock 결과는 현장 성능을 입증하지 않습니다. 정량 실증, LLM 추론 품질 및 실제 가동율·MTTR/MTBF 개선 효과는 아직 검증되지 않았습니다.

---

# JH CP v8 · RAG 원인분석 + 공정 실시간 모의 그래프 + 예지보전 피드백

> **학습·연구용 Mock 프로젝트.** 실제 설비 Trouble 기록이나 제조사 매뉴얼, 제품 허용 기준이 포함되지 않습니다. 이 코드는 설비를 제어하지 않고 원인 확정·작업허가도 하지 않습니다.




## v8 최신 기능 (2026-11-21)

- 공정 재생 시 **0~100초 진행 상태만 표시하는 가동율/변동폭 그래프**를 추가했습니다. 재생 동안 시간 커서와 최신 데이터 점이 이동하며 선은 점진적으로 그려집니다.
- 중간고사 연구 범위에 맞춰 **예지보전 피드백 메뉴**를 추가했습니다. 기본 가동율과 비가동율, 승인된 후속 조치를 가정한 예상 가동율/비가동율을 동기화된 움직이는 그래프로 비교합니다.
- **윤활유 20개 + 이차전지 20개** 합성 시나리오, 합계 **40개 시나리오 / 80개 모의 근거 레코드**를 포함합니다. 공개 자료는 메커니즘·공정 배경 참고 자료로만 사용하며 가상의 원인을 실증하지 않습니다.
- 가동율(가용율), 비가동율=100−가동율, 개선폭(%p)을 일관되게 계산했습니다. 이는 생산라인 병목 기반 대리값이며 **OEE, 실제 고장확률, 예측 잔여수명(RUL)**이 아닙니다.
- 재생, 일시정지, 재시작 및 사업·원인 변경 시 차트와 현재 시간/생산 KPI를 함께 갱신합니다. 공정과 예지보전 메뉴에서 동일한 재생 상태를 공유합니다.
- **자동 생성은 피드백과 모의 전망뿐**입니다. 작업자 검토·승인 없이 설비를 조작하지 않습니다.
- 연구 대응표·측정 가정: [`docs/MIDTERM_PREDICTIVE_MAINTENANCE_ALIGNMENT.md`](docs/MIDTERM_PREDICTIVE_MAINTENANCE_ALIGNMENT.md)

## v6 — 단일 Section 공정 맵 최적화 (2026-11-21)
- **윤활유 8개 설비 / 이차전지 배터리 10개 설비**를 한 SVG Section(기준 좌표 1200×500)에 균일 배치했습니다.
- **상단 좌→우, 하단 우→좌** 연결 방식으로 바꾸고 연결선은 설비 박스 밖의 통로만 통과하도록 했습니다.
- 공정별 **설비명·처리량·대기량·가동율**을 카드 내부에 표시하며 텍스트/막대가 박스 밖으로 넘어가지 않도록 했습니다.
- 한 Section 전체 너비를 쓰게 하고 위험·원인 상세 패널은 아래로 옮겨 맵이 눌리지 않도록 했습니다.
- 기존 **빨간 점멸, 위험정보 클릭, 가동율/변동율 그래프, Mock Agent 비교**는 그대로 유지합니다.
- 화면 미리보기: `preview_lubricants_optimized.png`, `preview_battery_optimized.png`.
- **실제 공장 치수·동선이 아닌 공정 순서 참고용 Mock 평면도**입니다.

## v3 신규: Red 계열 공정 시뮬레이션 UI

- 전체 제목과 제품 브랜드를 **JH CP**로 통일했습니다. 디자인은 기업용 레드/와인 톤을 참고한 독립 UI입니다(SK의 공식 화면·상표·로고를 사용하지 않음).
- 첫 화면에 **공정 시뮬레이션** 탭을 추가했습니다. 윤활유 8단계, 이차전지 배터리 10단계를 시각화하며, 각 업종의 공개 제조공정 설명을 바탕으로 작업 순서를 단순화했습니다.
- 기존 v3에는 각 사업 **12개** 원인이 있었으며, 최신 v8은 각 사업 **20개**로 확장했습니다. 선택된 시나리오의 관련 설비에 **빨간 점멸 점**과 **목업 병목**이 표시됩니다.
- 빨간 점 클릭 → 위험부위·분석결과·위험/안전 안내·근거·점검항목·해결방안 및 연계된 Mock 이력 출력.
- 재생/일시정지/다시 시작, 시나리오 전환, JSON 다운로드, 상세 패널에서 기존 **Agent 원인 분석으로 전달** 기능.
- `GET /api/process-scenarios?domain=lubricants|battery` 와 `GET /api/process-simulation?domain=battery&cause_id=BAT-COAT-A&tick=6` API 신규 제공.
- **실시간 PLC, MES, SCADA 연동 없음**, 물리 시뮬레이션 아님. 공정 처리량/가동률/대기량은 전부 임의 설정된 **합성 Mock 수치**입니다.
- 외부 공정 근거 및 화면의 범위/한계는 [`docs/PROCESS_SIMULATION_SOURCES.md`](docs/PROCESS_SIMULATION_SOURCES.md) 참고.

## 1. 기존 v2에서 반영된 기능 (이력 설명)

| 항목 | v2 구현 |
|---|---|
| 사업 분류 | **윤활유(lubricants)** / **이차전지(battery)** 강제 검색 분리 |
| Mock 지식베이스 | 각 사업 **24개 기록(12개 원인 × Trouble+가상 점검 안내)**, 총 **48건** |
| Mock 평가 | 사업별 12건씩 총 24건 (지식 문서 ID와 분리, 시나리오 생성 규칙은 공유) |
| 입력 | 설비·공정·Alarm·증상·운전 조건·품질·관찰·제품군·Context 태그·단위가 있는 측정값 |
| 검색 | 증상 TF-IDF 기준선 / Context 가중 Hybrid / 선택적 로컬 문장 임베딩 Hybrid |
| 응답 | 출처 연결된 원인 Top 3, 관련성 점수, 근거, 점검항목, 승인 조건, 추가 질문 |
| 생성형 AI | OpenAI API가 설정된 경우 **검색된 원인 ID의 재순위화만** 허용 |
| 연구 평가 | 사업별 Top-1, Top-3, MRR@3, Wilson 구간, 오류 유형, 전문가 평가, 실측 시간 비교 |

## 2. 3단계로 실행하기 (Windows)

1. 프로젝트 ZIP 압축을 풀고 Python **3.11 이상** 설치 여부를 확인합니다.
2. `start_windows.bat` 더블 클릭 (처음 실행 시 `requirements.txt` 패키지 설치, 인터넷 연결 필요).
3. 서버가 정상적으로 준비되면 기본 브라우저가 **http://127.0.0.1:8000**을 자동으로 엽니다. 사업 카테고리를 선택하고 **카테고리 예제 불러오기 → 원인 분석**을 누릅니다. (포트 충돌·서버 실행 실패 시 자동으로 열지 않습니다.)

자동 실행이 되지 않을 때는 기본 브라우저 설정을 확인하고 **http://127.0.0.1:8000**에 직접 접속하세요. 실행 중인 검은색 서버 창을 닫으면 서비스도 종료됩니다.

macOS/Linux:
```bash
bash start_mac_linux.sh
```

또는 수동 설치:
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

**OpenAI API 키는 필수가 아닙니다.** 기본 검색/분석과 모의 평가는 로컬 CPU에서 수행됩니다. 선택적 LLM 모드를 켜려면 시스템 환경변수 `OPENAI_API_KEY`를 지정합니다. 개인키를 코드나 Git 저장소에 넣지 마세요.

## 3. 실습 예시

### 윤활유 사업
- 공정: `원료 계량·혼합`, 설비: `블렌딩 탱크 LB-101`, Alarm: `LUB-VISC-01`
- 증상: `혼합 완료 후 점도 검사값 편차`
- Context A: `투입로그이상, 계량불일치` → 예시 상위 원인 `LUB-BLEND-A` (원료 계량·투입비율 오류)
- Context B: `시험온도불일치, 원료로그정상` → 예시 상위 원인 `LUB-BLEND-B` (시험 온도 보정·시험 절차 오류)

### 이차전지 사업
- 공정: `슬러리 코팅`, 설비: `전극 코터 BC-101`, Alarm: `BAT-COAT-01`
- 증상: `코팅 두께 편차 증가`
- Context A: `공급압변동, 유량요동` → 예시 상위 원인 `BAT-COAT-A` (슬롯다이 공급 유량 불안정 가능성)
- Context B: `웹텐션변동, 유량정상` → 예시 상위 원인 `BAT-COAT-B` (웹 장력 제어 이상 가능성)

각 사례는 예제 버튼으로 자동 입력되며 측정값은 모두 **가상의 편의상 설정 수치**입니다. 특히 배터리 전압·노점·잔류 용매 등은 작업 허용치나 안전 기준을 뜻하지 않습니다.

## 4. API

- `GET /api/health` : 데이터 수, 사업별 기록 수, LLM/로컬 임베딩 설정
- `GET /api/example?domain=battery` : 사업별 모의 입력
- `GET /api/sources?domain=lubricants` : 선택 사업의 검색 가능 근거
- `POST /api/analyze` : `{"data":{"domain":"battery", "equipment":"...", "symptom":"..."}, "retrieval_mode":"hybrid", "use_llm":false}`
- `POST /api/evaluate` : `{"domain":"battery"}` 또는 `{"domain":"all"}`
- `POST /api/upload-knowledge` : JSON 업로드로 **전체 지식베이스 교체**. `unverified` 문서 업로드 거부
- `POST /api/reset-knowledge` : 기본 Mock 자료 복원
- `GET /api/human-template`, `GET /api/expert-template` : 현장 시간 측정/전문가 채점 CSV 양식

분석 출력의 `score`는 상대적인 **유사도·검색 순위 점수**이지 원인이 실제로 발생했을 확률이 아닙니다.

## 5. 선택: 로컬 의미(임베딩) 검색

첨부 수업자료 16장 5~11쪽은 임베딩 기반 의미검색과 청킹, 재순위화를 설명합니다. 이 Prototype은 일반 PC 실행을 위해 TF-IDF를 기본 제공하고, 실제 의미 임베딩을 실험할 수 있는 확장 경로를 마련했습니다.

```bash
python -m pip install -r requirements-embeddings.txt
# EMBEDDING_MODEL_PATH 환경변수에 미리 내려받아 검증한 로컬 sentence-transformers 모델 디렉터리 지정
# 예: Windows powershell: $env:EMBEDDING_MODEL_PATH="C:\\models\\my-embedding"
python evaluate.py --semantic --out semantic_evaluation.json
```

**모델이 미설정이면 모드를 사용하지 못하도록 오류를 표시합니다.** 다운로드를 자동 실행하거나 가짜 의미검색 결과로 바꾸지 않습니다. 이 옵션은 이 답변 환경에서 모델 파일을 준비하지 않아 실제 성능 테스트를 진행하지 않았습니다.

## 6. 재현 가능한 가상 평가

```bash
python data/build_examples.py
python evaluate.py --domain all --out data/demo_report.json
python evaluate.py --domain lubricants --out lube_eval.json
python evaluate.py --domain battery --out battery_eval.json
python -m pytest -q
```

- `baseline`: 증상 + Alarm 텍스트 TF-IDF만 사용 (사람의 수작업 아님).
- `hybrid`: 텍스트 유사도 + 설비 + 공정 + Alarm + 구성 + 제품군 + Context 태그 + 동일 단위 측정값의 휴리스틱 점수.
- `semantic_hybrid`: 로컬 문장 임베딩과 위 Context 점수 결합 (선택적 실행).
- Top-1 = 1순위 정답 / 전체, Top-3 = Top 3 정답 포함 / 전체.
- MRR@3 = 평균 1/정답 순위 (Top 3 밖은 0).
- 95% Wilson 구간은 소규모 비율의 불확실성을 참고하기 위한 것으로, 모의 데이터의 실제 일반화 여부를 의미하지 않음.
- 측정된 CPU 처리시간과 현장 작업자의 종단간 시간을 구분. 수작업/AI 보조 시간을 CSV로 **짝지어 입력한 경우에만** 분석시간 단축률 산출.

## 7. 연구 설계상 중요한 한계

1. **지식/평가 ID는 다르지만 동일 시나리오 템플릿을 사용**하므로 실제 학습 데이터 누수와 비슷한 성격의 구조적 유사성이 있습니다. 현재 정확도는 코드 실행 및 구조 검증만 의미합니다.
2. 원인 후보 목록이 모의 지식에 정의된 원인들로 제한되며, 알려지지 않은 결함을 진단하는 능력을 검증한 것이 아닙니다.
3. `approved` 여부는 데이터 작성자가 표기한 필드입니다. 자동으로 원본 매뉴얼·개정번호·승인 여부를 검증하지 않습니다.
4. 장문 PDF/매뉴얼의 페이지 기반 청킹, 실제 설비 로그 시계열 모델, 결함심각도 모델, PLC/HMI 연동, 모델 학습은 구현하지 않았습니다.
5. 실제 현장 결론에는 공장별·설비별·기간별 분리 평가, 전문가 블라인드 채점, 안전성 평가, 작업자 검토시간 측정, 원인 표준화가 필요합니다.

추가 상세한 자료 적용 및 개선 검토는 `docs/REVIEW_AND_NEXT_STEPS.md`를 참고하세요.

## 8. 첨부 수업자료 반영

- **01장** 로컬 환경과 가상환경: `.venv`, 재현 가능한 패키지 선언.
- **02장** 학습/평가 분리, 분류 성능, 과적합 경계: 문서 검색 데이터/모의 평가 입력의 분리 및 한계 명시.
- **03장** 데이터셋/전처리 파이프라인: 문서 스키마, 레코드 정규화, 카테고리 분리, 정형 측정값.
- **07장** Transformer 입력·어텐션: LLM/임베딩 모듈은 사전학습 모델을 사용; 직접 학습했다고 주장하지 않음.
- **08장** GPT 및 in-context 생성/환각: 출처가 있는 원인 ID만 재순위화하고 시스템 프롬프트로 추측을 제한.
- **16장** RAG 검색기+생성기, 청킹, 재순위화: 증상 검색 기준선/Hybrid 및 임베딩 확장, 근거 출력/LLM 경로.

**실무 운용 전 반드시 조직의 데이터 보호 정책·현장 안전 SOP에 맞춘 별도 리뷰가 필요합니다.**


## Latest Update (v0.5.0)
- Collapsible sidebar with arrow toggle
- Scenario catalog prefetch/cache to reduce loading bottleneck
- Production info, utilization and downtime KPIs added to process simulation
