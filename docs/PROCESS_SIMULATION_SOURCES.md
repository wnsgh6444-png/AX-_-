# JH CP · 제조공정 시뮬레이터 출처와 구현 범위

## 1. 공개 자료로 확인한 공정 흐름 (실증 공정값 아님)

### 윤활유 (8개 시각화 단계)
원료 저장 → 원료 이송 → 원료 계량 → 가열·혼합 → 품질 시험 → 정밀 여과 → 완제품 저장 → 충전·포장.

- Pennine Lubricants, **Manufacturing Process**: 베이스 오일 선택, 정량 투입/가열, 첨가제 혼합, 교반, 배치별 실험실 시험과 승인 뒤 충전이 기술되어 있음. https://www.penninelubricants.co.uk/about-us/manufacturing-process/
- ACS Omega, **Strategic Optimization of the Flushing Operations in Lubricant Manufacturing and Packaging Facilities**: 윤활유 혼합 공정과 제품 전환 시 플러싱 관련 전문 논문. https://pubs.acs.org/doi/10.1021/acsomega.3c04668
- KOCTECH, **Lube Oil Blending**: 저장·이송·도징·혼합·여과·완제품 탱크·충전 설비 사례. https://koctechprocess.com/pages/lube-oil-blending.html

**한계:** 위의 8단계는 시각화용 한 가지 대표 배치 제조 시나리오입니다. 실 제조라인에서는 여과와 시험 순서가 다르거나 생략·통합될 수 있고, 라인 종류에 따라 세정/리워크/중간 저장 공정이 더 존재합니다.

### 이차전지 (10개 시각화 단계)
슬러리 혼합 → 전극 코팅 → 전극 건조 → 압연 → 슬리팅 → 건조실·조립 → 탭 용접 → 전해액 주입 → 화성 → 최종 검사.

- Fraunhofer FFB, **The Production Process of a Lithium-ion Battery**: 슬러리 제조·코팅/건조·압연/슬리팅·진공 건조·조립·접합·전해액·화성·최종 검사 등을 상세 설명. https://www.ffb.fraunhofer.de/en/Events/skill---scale-up/Manufacturing_Chemistry_Battery_Cell.html
- OSHA, **Lithium-ion Battery Safety — Hazards**: 전해액, 전기 에너지, 화재·열폭주 위험, 화학물질의 일반 위험 확인. https://www.osha.gov/lithium-ion-battery-safety/hazards
- Gen Re, **Production of Lithium-Ion Batteries**: 혼합/코팅/건조/압연/주액/화성 공정별 발생 가능한 위험 항목. https://www.genre.com/int/knowledge/publications/2024/april/pmint24-2-en

**한계:** 건조실 환경은 별도의 지원설비로, 실제 제조 라인에서 항상 단일 순차 공정인 것은 아닙니다. 전극 2차 건조, 추가 가공, 조립/용접, 전해액 주입, 숙성·디개싱 등은 생산 방식에 따라 달라집니다. 본 화면은 단순화된 **셀 제조 공정**이며 완제품 배터리 팩 제조를 모두 포괄하지 않습니다.

## 2. Mock 시나리오와 시각화 로직

- `agent/process_sim.py`의 `STATIONS`: 도메인별 대표 공정 카드 배열.
- `CAUSE_LOCATION`: 각 산업 12개 Mock 원인 ID를 **특정 공정과 설비 구성 위치**에 일대일로 연결(총 24개).
- 빨간 점은 **선택한 Mock 사고 시나리오의 원인위치**입니다. 표시된 사건이 실제 발생했다는 의미가 아닙니다.
- `tick` 값이 증가하면 해당 공정의 *모의 처리량*을 낮추고 가동률·대기량을 바꿉니다. 가장 낮은 모의 처리량의 공정을 "목업 병목"으로 표시합니다. 이는 실제 제조능력·공정간 처리량 단위 정합성·물리적 모델이 검증된 병목 분석이 아닙니다.
- 원인·점검 및 권장 조치 텍스트는 해당 원인 ID의 **로컬 Mock Trouble/매뉴얼 레코드**에서 가져오며, 제조사 공개 공정 설명에서 실제 진단 사실로 뽑은 문장이 아닙니다.
- 대응 내용은 현장 작업 지시가 아니며, 설비 조작·고전압/전해액/용접 등 위험 작업을 자동 수행하지 않습니다.

## 3. 실제 공장 실증에 필요한 작업

공정별 설비 ID/위치 좌표와 공정 흐름 검증, MES/SCADA·센서 태그·단위 표준화, 사고 발생 시점과 LOT 상관관계, 위험성 평가(HAZOP/FMEA), 승인된 설비 SOP·화재/전기 안전 검토, 전문가 블라인드 평가 및 로그 접근 통제 등이 필요합니다. 이 절차가 선행되지 않으면 현재 화면을 디지털 트윈이나 안전 모니터링 시스템으로 사용해서는 안 됩니다.
