# 활력통 · Vitality Hub

전국 공원, 실외운동기구, 대관 공간, 자연휴양림을 찾는 비회원 반응형 웹 서비스. React + TypeScript, FastAPI, PostgreSQL 16, PostGIS, pg_trgm, pgvector 구성.

## 실행

Docker Desktop 또는 Docker Engine과 Compose 환경에서 저장소 루트 기준 실행.

1. `data/`에 아래 네 표준데이터의 원본 CSV를 넣거나, 네 API 활용 승인을 받은 키를 루트 `.env`의 `DATA_GO_KR_KEY`에 설정. 데이터와 키는 저장소에서 제외.
2. `docker compose up --build -d` 실행. 첫 CSV 정제 중에는 페이지가 열리지 않을 수 있음.
3. [서비스](http://127.0.0.1:8000) · [상태](http://127.0.0.1:8000/api/status) · [API 문서](http://127.0.0.1:8000/docs) 확인.
4. `docker compose logs -f app` 로그 확인. `docker compose stop` 종료. 데이터는 이름 있는 볼륨에 유지.

| CSV 파일명 | 공공데이터포털 |
|---|---|
| 전국도시공원정보표준데이터.csv | [15012890](https://www.data.go.kr/data/15012890/standard.do) |
| 전국공공시설개방정보표준데이터.csv | [15013117](https://www.data.go.kr/data/15013117/standard.do) |
| 전국휴양림표준데이터.csv | [15013111](https://www.data.go.kr/data/15013111/standard.do) |
| 전국실외운동기구설치정보표준데이터.csv | [15139207](https://www.data.go.kr/data/15139207/standard.do) |

## 선택 설정

루트 [.env.example](.env.example)을 참고해 **사용할 항목만** `.env`에 설정 후 `docker compose up -d` 실행. 기존 .env가 있다면 해당 항목만 수정. 포트 변경은 PORT 사용.

| 변수 | 동작 |
|---|---|
| GEMINI_API_KEY | [Google AI Studio](https://aistudio.google.com/apikey) 키. 설정 시 선택 활성화. 기본 검색은 항상 일반 모드. 무료 사용 가능 여부와 할당량은 본인 프로젝트의 [요금 안내](https://ai.google.dev/gemini-api/docs/pricing) 확인 |
| OPENAI_API_KEY | [OpenAI](https://platform.openai.com/api-keys) 선택 활성화 |
| ANTHROPIC_API_KEY | [Claude](https://platform.claude.com/) 선택 활성화 |
| GEMINI_MODEL, OPENAI_MODEL, ANTHROPIC_MODEL | 각 계정의 사용 가능 모델로 변경 가능 |
| DATA_GO_KR_KEY | 네 표준데이터의 서비스 키. 앱 시작 시와 직전 수집 종료 24시간 후 갱신 |
| POSTGRES_PASSWORD | 최초 DB 생성 시 지정. 기존 볼륨의 비밀번호는 환경변수 수정만으로 바뀌지 않음 |

키가 없으면 CSV와 일반 검색으로 동작. AI 모드에서 검색어만 선택한 외부 제공사로 전송. AI 실패 시 일반 검색으로 복귀하며 다른 제공사로 자동 전송하지 않음. 즐겨찾기는 현재 브라우저에만 저장. 단일 사용자 로컬 실행 환경이며 공개 배포 전에는 접근 제어와 API 사용량 제한 필요.

## 데모

- ‘이천에서 10명이 모일 무료 회의실’ 검색 후 상세정보에서 휴관일, 연락처, 지도 링크 확인
- ‘대전 동구 트위스트’ 검색 후 저장하고 새로고침해 저장 목록 확인
- ‘내 주변’ 허용 후 상세 필터에서 검색 반경 설정. 좌표 없는 시설은 반경 검색에서 제외
- ‘무료 숙박 휴양림’은 무료 숙박을 입증하는 필드가 없어 빈 결과 처리

## 운영

- `docker compose ps`로 db와 app 상태 확인. API 갱신 실패 시 기존 데이터 유지. `/api/status`는 마지막 성공한 출처, 시각, 원본 건수, 검색 항목 수와 키 설정 여부 반환.
- 기존 볼륨에 새 CSV를 수동 반영할 경우 `docker compose exec app python -c "from service.catalog import csv_rows,install; install([csv_rows(i) for i in range(4)],'CSV')"` 실행. 현재 검색 스냅샷이 교체되며 API 자동 갱신이 활성화된 경우 다음 수집 시 다시 변경 가능.
- `docker compose up -d --build`로 코드 변경 반영. 첫 실행 이후 DB가 채워져 있으면 CSV 재적재 생략.

## 개발 및 검증

Python 3.11 이상, Node.js 24 권장. 백엔드가 빌드한 웹 정적 파일을 함께 제공.

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
npm --prefix web ci
npm --prefix web run build
docker compose up -d --build --wait
cd web
npx playwright install chromium
npm test
```

### 검색 품질 평가

실행 중인 앱에 고정 평가셋 62건을 보내 Hit@1·Hit@3·MRR, 조건 위반율, 누락, AI 폴백율, 지연 p50·p95를 산출하고 `eval/reports/<label>.json`·`.md`로 저장. 정답은 검색 코드와 별개로 데이터 필드 SQL로 산출하며, 데이터가 바뀌면 `python -m eval.build_cases`(db 컨테이너 필요)로 재생성.

```sh
python -m eval.run_eval                       # 일반 검색 → eval/reports/keyword
python -m eval.run_eval --provider Gemini     # 키가 설정된 AI 제공사
```

Windows에서 기존 Edge를 활용할 경우 Playwright 브라우저 설치 대신 PowerShell에서 `$env:BROWSER_CHANNEL="msedge"` 설정. 브라우저 테스트는 로컬 CSV 또는 CI 테스트 데이터 기준. 원격 API로 자료가 갱신되면 사례별 정답 재검토 필요.

[구현 명세 및 인수 기준](docs/implementation.md) · [데이터 수집](service/catalog.py) · [검색](service/search.py) · [화면](web/src/main.tsx)

구현 기준은 위 문서와 service/, web/ 경로. 기존 src/vitality_hub/와 초기 기획 자료는 실행 경로에서 분리.
