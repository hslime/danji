# scripts/redev — 재개발·재건축 분석 페이지 생성 파이프라인

특정 정비구역(예: 방배5·방배6)의 실거래 흐름을 정리한 정적 HTML 분석 페이지를
만드는 일회성/수동 파이프라인. 라우틴 데이터 갱신과 무관하며 프로젝트 루트에서 실행한다.

## 3단계 흐름

```
1) gen_redev_data.py     apt.db 조회 → 분기별 시세 배열(_chart_data.js)
        │                  (Chart.js 용 VILLA_* / HOUSE_* 데이터)
        ▼
2) make_bangbaeN_config.py   구역별 콘텐츠 config JSON 생성
        │                  (수치·타임라인·HTML 조각이 하드코딩된 데이터 스냅샷)
        ▼
3) gen_redev_page.py     config + data + redev_template.html → 최종 HTML 페이지
```

## 실행 예시

```bash
# 1) 차트 데이터 추출 (방배동, 서초구 11650)
python scripts/redev/gen_redev_data.py --sgg_cd 11650 --umd_nm 방배동 \
    --db data/apt.db --out docs/templates/_chart_data.js

# 2) 구역별 config JSON (docs/templates/config_bangbae5.json 생성)
python scripts/redev/make_bangbae5_config.py

# 3) 페이지 렌더
python scripts/redev/gen_redev_page.py \
    --config docs/templates/config_bangbae5.json \
    --data docs/templates/_chart_data.js \
    --template docs/templates/redev_template.html \
    --out docs/bangbae5_redevelopment.html
```

## 참고

- `make_bangbaeN_config.py` 는 로직이 아니라 **구역 고유 콘텐츠 데이터**다. 새 구역을
  추가하려면 기존 파일을 복사해 수치·타임라인·평형 배분표를 교체한다.
- 템플릿: `docs/templates/redev_template.html` (공용, git 추적).
- 중간 산출물(`config_*.json`, `_chart_data*.js`)은 `.gitignore` 처리됨.
- 최종 페이지(`docs/*_redevelopment.html`)는 무시하지 않으므로, 결과물로 커밋할지는 선택.
