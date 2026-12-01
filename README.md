# 메디루트 | 3단계 진료 교수 추천 · 병원 길찾기

경기 남부 5개 대학병원 대상 산업공학종합설계 **시연용 프로토타입**입니다.

## 변경된 사용자 흐름

1. **진료 분야 선택**: 진료과 → 부위/분야 → 세부 증상 선택.
2. **추천 교수 결과**: 진료 전문성(0.8×진료적합성 + 0.2×경력점수) 높은 순으로 가상 교수 카드 표시. 각 카드에 **길찾기** 버튼. 위치 권한을 허용한 경우 출발지와 병원 대표점의 **직선거리** 표시.
3. **병원 길찾기**: 카드의 교수 소속 병원으로 목적지 고정. 내 현재 위치·장소 검색·지도 클릭으로 출발지 선택 → 자동차/대중교통/도보/자전거 선택 → API 경로 소요시간·이동거리 및 접근성 점수 조회. 별도의 카카오맵으로 열기도 가능.

현재 **예약하기 버튼을 구현하지 않았습니다.** 교수/진료적합성/경력 데이터는 `data/mock_professors.json`의 가상 테스트 값입니다. 실제 임상 적합성을 주장하지 않습니다.

## VS Code 기존 `mediroute-clean` 프로젝트에 업데이트

**업데이트 전 기존 폴더를 백업하세요.** 다운로드한 `mediroute-three-step-update.zip` 압축을 해제한 뒤, 압축 속 파일/폴더를 아래 폴더에 합쳐 복사합니다.

```text
C:\Users\subak\mediroute-clean\
├── .env                  ← 유지 (덮어쓰거나 GitHub에 업로드 금지)
├── .venv/                ← 유지
├── .git/                 ← 유지
├── .gitignore
├── app.py                ← 업데이트
├── recommendations.py   ← 기존 DB 연동 지점 유지
├── specialties.py       ← 새 파일
├── data/
│   └── mock_professors.json
├── templates/
│   └── index.html       ← 업데이트
├── static/
│   ├── app.js           ← 업데이트
│   └── style.css        ← 업데이트
├── tests/
│   └── test_app.py
└── requirements.txt
```

`.env`, `.venv/`, `.git/`는 **복사/덮어쓰기/삭제하지 않습니다.** 업데이트 압축에는 이 3개가 포함되지 않습니다.

### 1. 로컬 실행

PowerShell에서 `mediroute-clean` 폴더를 열고:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py
```

브라우저: <http://localhost:5000>

`requirements.txt`가 이미 설치되어 있다면 첫 명령어는 생략 가능합니다. PowerShell 활성화 스크립트를 실행할 필요 없이 `.venv`의 Python을 직접 사용합니다.

### 2. 카카오 키 설정

로컬 `.env` (기존 값을 유지하거나 유효한 키로 설정):

```env
KAKAO_JAVASCRIPT_KEY=발급받은_JavaScript_키
KAKAO_REST_API_KEY=발급받은_REST_API_키
ACCESSIBILITY_LIMIT_MINUTES=180
```

서버의 REST 키는 HTML/JavaScript에 노출하지 않습니다. 카카오 개발자센터의 JavaScript SDK 허용 도메인에 로컬 URL과 Render URL이 모두 등록되어야 지도 표시가 됩니다. 키 없이도 진료 분야 선택 및 가상 교수 목록은 확인할 수 있지만 장소 검색/실제 경로·지도는 제한됩니다.

### 3. 실제 화면 확인 순서

1. 진료과 `정형외과` → 부위 `무릎` → 세부 항목을 하나 선택 → `추천 교수 보기`.
2. `가상 교수 A`의 `길찾기` → **아주대학교병원**이 도착지로 고정되는지 확인.
3. `내 현재 위치 사용` 또는 `수원역` 장소 검색 → 자동차/대중교통/도보/자전거 선택 → `경로·이동시간 확인`.
4. 경로 결과의 예상 시간, **실제 이동거리**, 접근성 점수(`180`분 기준)를 확인.
5. `추천 교수 목록으로` → 다른 교수의 `길찾기`를 눌러 도착지가 바뀌는지 확인.

**주의:** 추천 카드의 `직선거리`와 길찾기 화면의 `실제 이동거리`는 서로 다른 수치입니다. 거리 표시는 위치 허용 또는 출발지 입력이 있을 때만 제공하며, 값을 모를 때 임의로 채우지 않습니다.

## GitHub → Render 자동 반영

1. VS Code에서 `Ctrl + Shift + G` → 변경 파일 Stage → Commit → Sync Changes(Push).
2. Render의 Auto-Deploy가 `On Commit`이고 연결 브랜치가 `main`이라면 자동 배포됩니다.
3. 이번 기능 변경만으로 **Render Environment 값을 바꿀 필요는 없습니다.** 신규 키/기준시간을 바꿀 경우에만 Environment를 수정합니다.
4. 배포 사이트 접속 후 강력 새로고침(`Ctrl + Shift + R`).

## 백엔드 API / DB 연결

| HTTP | 경로 | 기능 |
|---|---|---|
| GET | `/api/specialties` | 진료과/부위/세부 질환 UI 옵션 |
| GET | `/api/recommendations?department=정형외과&condition=무릎` | 전문성순 가상 교수 목록 |
| GET | `/api/hospitals` | 고정된 5개 병원 위도·경도 |
| GET | `/api/search?q=수원역` | 카카오 장소 검색 |
| POST | `/api/route` | **선택한 병원 한 곳의 경로** 조회 |
| POST | `/api/evaluate` | 이전 5개 병원 비교 API (호환성 유지) |

`POST /api/route` 요청 예시:

```json
{"hospital_id":"ajou","lat":37.25,"lng":127.05,"mode":"car"}
```

`hospital_id`만으로 목적지를 결정하므로 프런트에서 임의 병원 좌표를 보내지 않습니다. `app.py`의 `HOSPITALS`에 기존의 고정 좌표 5개를 사용합니다. 실제 병원 출입구로 확인·보정한 뒤 운영할 것을 권장합니다.

실제 교수 DB 연동 시 `recommendations.py`의 `load_professors()`를 DB 질의로 교체하세요. 필요한 필드는 기존 파일 주석에 기록돼 있습니다. `specialties.py`의 세부 질환 입력은 현재 UI 시연용이며, 진료적합도 점수는 **부위/분야 단위**의 가상 값입니다. 질환 단위 정확도를 주장하려면 DB에 진료 분야별 상세 매핑을 구현해야 합니다.

## 확인 및 제약

- Python 및 JavaScript 구문 검사, 카탈로그·추천 순위 정렬, 목업 API를 사용한 3화면 브라우저 테스트를 실시했습니다.
- 실제 API 키가 없으므로 **카카오 SDK 지도, 길찾기 REST API 실호출, Render 통합 배포**는 사용자 환경에서 추가 검증해야 합니다.
- 위치 정보는 파일/DB에 저장하지 않고, 경로 조회 시에만 서버로 전송합니다. 프로덕션 운영 시 로그/보존 정책도 검토해 주세요.
- 연구용 접근성 점수: `max(0, 1 - 이동시간(분)/180)`; 카드 UI에서 100배 점수로 표시.

## MediRoute — 예약대기 2차 업데이트 (시연용)

주의: 실제 의료기관 예약/환자 정보와 연결하지 마세요. 현재 GitHub의 기존 통합예약 코드 구조에 대한 패치입니다.
1. HeidiSQL에서 현재 Render가 사용하는 Railway DB 선택. 먼저 백업하고 02_wait_schema.sql 실행.
   기존_미연동_활성대기 결과가 0인지 확인. 0이 아니면 중단 (기존 활성 대기의 선택 분야, 배정 슬롯, 기한을 확인해야 함).
   대기연동은 기존 대기/예약과 연결되는 보조 테이블. 기존 테이블 삭제/변경 없음.
   웹 DB 계정에는 대기/대기연동 SELECT, INSERT, UPDATE 및 기존 예약 관련 권한 필요.
2. 기존 웹앱 코드가 깨끗한 상태에서 VS Code 터미널(프로젝트 루트, .venv) 실행.
   python "압축 해제 경로\apply_wait_update.py" --project . --check
   CHECK OK 후 같은 명령에서 --check만 제거. 원본 수정 파일은 .secrets/wait_backup_...에 보존.
   기존 .env, DB 인증서, app.py, db.py, db_api.py 및 카카오 API는 수정하지 않음.
3. python -m py_compile booking_api.py waitlist_api.py waitlist_worker.py
   python app.py, http://127.0.0.1:5000 에 접속. 기존 로그인부터 회귀 테스트.
4. 가상 회원 A, B, C로 같은 교수/마감 날짜를 선택. B, C 대기 신청 후 A의 예약 취소.
   B의 마이페이지에서 지금 확정하기/타이머, C의 순번 확인. 다른 회원 일반 예약으로 슬롯 선점 불가.
   B 확정 -> 기존 완료 화면, 예약전환/확정예약ID, C는 대기 유지. B 취소 -> C에게 배정.
   또는 B 배정 후 대기 취소 -> C 배정. 만료 테스트는 테스트 전용 DB에서만 수행.
5. 기존 Render 브랜치(main 등)에서 Commit/Sync Changes. .env/.secrets/SQL 백업 업로드 금지.
   기존 웹 서비스 환경변수 그대로. Render Live 후 실제 사이트로 재시험.
6. 만료 처리: 앱 요청과 홈/대기 화면 15초 폴링 시 서버가 만료를 처리하며 서버 확정 기한은 엄격히 검사.
   앱이 전혀 사용되지 않을 때도 다음 대기자를 배정하려면 별도 Render Cron Job을 동일 저장소/브랜치로 생성.
   Build: pip install -r requirements.txt / Command: python waitlist_worker.py / Schedule: * * * * *
   DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, DB_SSL_CA 및 CA secret file을 크론에도 설정.
   Cron 서비스 과금은 Render에서 확인. 앱 내 알림만 구현하며 SMS/이메일/푸시 발송은 하지 않음.

확률: 180일 내 희망일 경과한 연동 대기 중 동일 초기 순번의 예약전환/종료 비율. 교수별 20건 이상 우선, 전체 교수 동일 순번 20건 이상 차선.
   이력이 부족하면 180일 내 지난 진료 슬롯 중 유사 잔여일수 시점에 예약 중이었던 슬롯의 취소율 q (교수별 30건 이상, 전체 30건 이상 차선).
   현재 예약 슬롯 n, 미배정 FIFO 순번 k에 대해 P(X>=k), X~Binomial(n,q). 앞선 대기자가 모두 확정하고 본인도 기한 내 확정한다는 조건부 추정.
   관측 전환율이 적은 표본이라도 존재하고 취소 표본이 부족하면 소표본 표시. 모두 없으면 산정 보류. 높음>=70%, 보통>=30% 및 <70%, 낮음<30%.
   현재 순번으로 초기 순번별 이력을 대입하는 것은 근사. 실제 병원 확률이 아님. 기존 대기 기록은 예약 링크가 없으므로 관측 전환율에 포함하지 않음.

정책: 대기 자리번호(물리적 자리)와 FIFO 실제 순번 분리. 배정받은 사람은 미배정 대기 순번에서 제외. 등록일시 동률은 자동 증가 등록순서.
   배정 슬롯은 일반 예약에서 잠금. 확정 기한은 min(배정시각+2시간, 진료 시작). 기한 만료/대기 취소 시 다음 대기자에게 배정.
   직접 SQL로 예약 상태만 변경하면 배정 로직을 거치지 않음. 모든 취소는 앱 API를 사용.
   동일 교수/날짜 대기 중 일반 예약하려면 대기 취소 후 예약. 이 시연에서 진료 관리자가 별도로 차단한 슬롯과 취소 슬롯을 구분할 별도 플래그 없음.
   제공된 PDF의 '이번엔 넘기고 계속 대기' 대신 '나중에 확인(기한 유지)' 및 '대기 취소 및 자리 넘기기' 제공. 재대기 정책 미정.
   문법/패치 검사만 완료. 실 Railway 데이터/동시성/Render 실행 검증은 사용자가 해야 함.
