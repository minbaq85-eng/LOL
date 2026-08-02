# 파이어애크헌터 원딜 코치 — Riot API 연동 버전

이 파일은 `파이어애크헌터#KR1` 계정의 최근 솔로랭크 전적을 Riot API로 가져와서 원딜 관점으로 분석하는 FastAPI 버전입니다.

## 1. Render 적용 방법

1. GitHub에 이 폴더를 업로드합니다.
2. Render에서 **New Web Service**를 만듭니다.
3. 저장소를 연결합니다.
4. Build Command:

```bash
pip install -r requirements.txt
```

5. Start Command:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

6. Render의 **Environment**에 아래 값을 추가합니다.

| Key | Value |
|---|---|
| `RIOT_API_KEY` | 본인이 받은 `RGAPI-...` |
| `RIOT_REGION` | `asia` |
| `RIOT_PLATFORM` | `kr` |
| `RIOT_GAME_NAME` | `파이어애크헌터` |
| `RIOT_TAG_LINE` | `KR1` |

API 키는 절대 HTML 파일이나 공개 GitHub 코드에 넣지 마세요.

## 2. 내 PC에서 실행하는 방법

```bash
pip install -r requirements.txt
```

`.env.example` 파일을 복사해서 `.env`로 이름을 바꾼 뒤, API 키를 넣습니다.

```bash
uvicorn main:app --reload
```

브라우저에서 아래 주소를 엽니다.

```text
http://127.0.0.1:8000
```

## 3. 화면에서 하는 일

- `20게임 분석`, `50게임 분석`, `100게임 분석` 버튼을 누르면 Riot API에서 최근 랭크 전적을 가져옵니다.
- 승률, 평균 KDA, 분당 CS, 분당 딜량, 챔피언별 승률, 패배 원인, 다음 게임 미션을 보여줍니다.
- 미스포춘 중심으로 원딜 코칭 문구가 나오도록 기본 세팅했습니다.

## 4. 자주 나는 오류

### 403 오류

API 키가 만료됐거나 잘못된 경우입니다. Riot 개발용 API 키는 24시간마다 만료됩니다.

### 429 오류

Riot API 호출 제한입니다. 잠시 기다렸다가 다시 누르세요.

### 계정 조회 실패

Riot ID와 태그를 확인하세요.

```text
파이어애크헌터#KR1
```
