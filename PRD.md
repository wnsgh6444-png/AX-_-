# PRD · JH CP v3: Lubricants / Secondary Battery Troubleshooting Agent

**Purpose:** support human root-cause investigation of manufacturing trouble for two business categories using curated evidence (not control equipment).

## User story
An equipment/process engineer selects a business (`lubricants` or `battery`), provides equipment / Alarm / operating context / quality / observation / mock readings, and receives up to three cited candidate causes, their evidence, read-only checks, additional questions and safety notice. The operator can add findings and rerun the comparison.

## In scope for research MVP
- Strict domain filter on every RAG search; cause IDs must start with `LUB-` or `BAT-`.
- Normalized structured input and source metadata, source verification label.
- TF-IDF symptom-only baseline, TF-IDF + structured context hybrid, optional locally installed sentence-embedding hybrid.
- Optional OpenAI LLM *candidate-only* reranking. Candidates not in retrieved evidence are ignored; basis/actions are rendered from source records, not newly generated.
- Mock cases (48 source records, 24 holdout evaluation inputs; 12 cases per domain).
- Top-1, Top-3, MRR@3, per-domain splits, simple error classes, Wilson interval, comparative timing only from measured paired end-to-end entries.
- Source review, source JSON replacement, manual/expert CSV templates, export JSON.

## Out of scope
Equipment operation; interventions; approval workflows; authentic OEM thresholds and SOPs; real plant accuracy claims; security/compliance review; voice/ASR/TTS; live PLC/SCADA connection; online model training; deployment authentication and authorization.

## Data contracts
`TroubleInput`: domain, equipment, configuration, process, alarm, symptom, conditions, quality, observations, feedback, product_grade, lot_id, context_tags, measurements (key includes unit).

`SourceRecord`: same non-identifying context plus cause_id, cause, evidence, checks, actions, safety, risk_level, document_type, source, revision, verification.

`EvaluationCase`: case_id, input, true_cause_id, category, difficulty; kept in a separate file, never indexed by Retriever.

## Success criteria / testing
- Both business categories load with a separate example.
- No cross-domain citations; 100% of returned candidates have known allowed cause IDs.
- Same symptom and Alarm but different context returns different leading causes in specified synthetic fixtures.
- Empty/missing context and no evidence never cause a fabricated final diagnosis.
- Consistent JSON output, local execution, rerun, sample validation and repeatable metrics.
- Distinguish data set fixture accuracy and measured real-world effectiveness.

## Data governance and restrictions
No real factory data is included. `verification='synthetic'` explicitly marks fabricated records. `approved` is self-declared metadata, not objectively validated by the software. Human approval is required before any actual maintenance; especially battery energy sources, chemical and thermal hazards.

## v3 요구사항 — 시각적 공정 시뮬레이션

- 웹 제품명 JH CP, Red 계열의 독립적 기업형 스타일.
- 윤활유 8, 이차전지 배터리 10개 대표 공정 단계를 공개 공정자료에 근거해 표시.
- 두 사업 각 12개 Mock 문제/원인 시나리오를 공정 위치에 매핑.
- 원인/병목 위치의 빨간 점멸 표시 + 클릭 상세 보기(위험, 결과, 근거, 점검/조치).
- 비실시간 합성 처리량의 결정론적 시간 변화 및 재생/중지/재시작.
- 기존 RAG 원인 분석 화면으로 시나리오 연결. 현장 제어, 위험작업 자동화, 실제 디지털 트윈 성능 표방 금지.
