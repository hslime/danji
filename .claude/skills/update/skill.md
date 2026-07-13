---
name: update
description: 보유(활성) 지역의 아파트 실거래 데이터를 각 지역의 마지막 수집월부터 최신월까지 갱신하고, 월별 집계·신규 단지 마스터까지 반영합니다. 정기 갱신용.
argument-hint: "[--regions 코드...] [--max-months N] [--months-backfill N]"
allowed-tools: Bash(python *)
---

# /update — 아파트 실거래 데이터 정기 갱신

**Invocation:** `/update`
**Example:** `/update` · `/update --regions 11680 11740` · `/update --max-months 6`

엔진은 `scripts/monthly_refresh.py` 하나다. 이 스킬은 그 실행을 감싸고, 전후 상태를 확인해 결과를 사람이 읽을 수 있게 보고한다. (웹 관리자 패널의 "monthly_refresh" 버튼과 동일한 스크립트)

---

## 설계 원칙 (왜 이렇게 도는가)

"커버리지(빠짐없이)"와 "신선도(최근 달 재수집)"를 분리한다.

- **① 갭 메우기 (coverage, skip 모드)** — DB에 기록된 *마지막 수집월*부터 지난달까지 수집. 고정 창이 아니라 실제 마지막 수집월 기준이라, 며칠·몇 달 걸러 돌려도 **중간 달이 비지 않는다.** 이미 `success`인 달은 API 호출 없이 건너뛴다(넓은 갭도 실제 빈 달 수만큼만 비용).
- **② 신선도 갱신 (freshness, `--overwrite`)** — 최근 3개월(`--months-backfill`)을 강제 재수집. 국토부는 신고지연(계약 후 30일)·거래취소를 이후 몇 주~두 달에 걸쳐 반영하므로, 최근 달은 다시 긁어야 확정된다. `upsert`가 취소/정정을 `ON CONFLICT DO UPDATE`로 반영한다.

이후 같은 범위를 **aggregate**(단지×월×평형대 요약 통계 — 분석·리포트·웹이 읽는 테이블) → **complexes init**(신규 단지 마스터 등록) → **stations/schools rebuild** → **no_data 추세 점검** 순으로 처리한다.

- **종료월 = 지난달**: 진행 중인 당월(실거래 0~소수건, 미확정)은 건드리지 않는다.
- **멱등·재개 가능**: 쿼터 초과나 중단이 나도 다시 실행하면 성공한 달은 건너뛰고 이어서 채운다. 대량 백필은 `--max-months N`으로 1회당 상한(오래된 달부터).
- **범위**: 아파트(APT) 전용. 연립다세대/단독다가구(villa/house)는 이 스킬에서 다루지 않는다(추후 대응).

---

## Step 1 — 실행 전 현황 확인

```bash
python apt_analysis.py regions status --active-only
```

`최근월`(latest) 열을 확인한다. 활성 지역들이 어느 달에 멈춰 있는지가 이번 갱신의 시작점이다. 한글이 깨져 보이면 무시하고 코드·월·거래수 숫자로 판단한다.

## Step 2 — 갱신 실행

```bash
python scripts/monthly_refresh.py --db-path data/apt.db
```

옵션(필요 시):
- `--regions 11680 11740` — 특정 지역만
- `--max-months 6` — 갭이 클 때 1회 실행당 커버리지 개월 상한 (재실행으로 계속 진행)
- `--months-backfill 2` — 신선도 재수집 창 조정(기본 3)
- `--skip-complexes-init` / `--skip-no-data-trend` — 해당 단계 생략
- `--raw-xml keep` — 원본 XML 보존(기본 drop; 감사용일 때만)

**장시간 실행**: 활성 83개 지역을 순회하므로 수 분 이상 걸린다. 백그라운드로 돌리고 로그를 관찰할 것. `[RUN] ...` → `[DONE] monthly refresh completed`가 마지막에 나오면 정상 완료.

**에러 처리**: `--continue-on-error`가 기본이라 한 지역이 실패해도 다음으로 넘어간다. API `resultCode`가 000이 아닌 오류(쿼터 초과 등)가 반복되면 중단하고 사용자에게 보고한다.

## Step 3 — 실행 후 검증·보고

```bash
python apt_analysis.py regions status --active-only
```

확인 항목:
- 활성 지역들의 `최근월`이 지난달로 올라갔는가
- 새로 채워진 달의 `거래수`가 0이 아닌가 (일부 지역은 원래 0일 수 있음)
- `실패`(failed) 카운트가 늘지 않았는가 → 있으면 `python scripts/rerun_incomplete_months.py`로 재수집

`reports/<지난달>_no_data_trend.txt`에 no_data 점검 결과가 저장된다. 사용자에게 시작월→종료월, 갱신된 지역 수, 신규 거래 개요를 요약 보고한다.

---

## 참고

- 신규 단지는 `complexes init`으로 등록되지만 **좌표가 없어** 지도·역세권/학군 매핑에는 바로 안 잡힌다. 좌표가 필요하면 별도로 `python apt_analysis.py complexes geocode`(대화형 확인 + Kakao API) 실행.
- 마지막 수집월 계산은 `scripts/monthly_refresh.py`의 `earliest_needed_month()`가 `ingestion_month_status`를 조회해 수행한다.
- 관련 스크립트: `scripts/rerun_incomplete_months.py`(부분/실패 월 재수집), `scripts/no_data_trend.py`(no_data 정합성).
