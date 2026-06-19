# 비트코인 뉴스 → 텔레그램 자동 알림 봇

월 $0. GitHub Actions로 24시간 자동 실행. 서버 불필요.

- **속보 모드**: 15분마다 체크 → 연준/기관/규제/전쟁/시장급변 관련 신규 뉴스를 즉시 발송
- **일일 요약**: 매일 아침 8시(KST) 지난 24시간 뉴스를 카테고리별로 정리해 발송

---

## 수집 소스 (전부 무료)

| 카테고리 | 소스 |
|---|---|
| 🏛 연준/FOMC | Federal Reserve 공식 RSS (press_all, monetary) |
| 🐋 기관/자금흐름 | Google News RSS (BlackRock, MicroStrategy, ETF, whale) |
| ⚖️ 규제/정치 | Google News RSS (SEC, ETF, regulation) |
| ⚔️ 지정학/전쟁 | Google News RSS (war, sanctions, oil) |
| 📊 거시지표 | Google News RSS (CPI, inflation, jobs) |
| 🪙 크립토 | Cointelegraph, CoinDesk, Decrypt, Bitcoin.com, The Block |
| (선택) | CryptoPanic API — 토큰 넣으면 자동 추가 |

---

## 설치 (약 15분, 1회만)

### 1단계 — 텔레그램 봇 만들기
1. 텔레그램에서 **@BotFather** 검색 → `/newbot` → 봇 이름 지정
2. 받은 **토큰** 복사 (예: `7123456:AAH...`)
3. 본인 chat id 확인: **@userinfobot** 에게 아무 메시지나 보내면 숫자 id 표시
   - (채널로 받고 싶으면 채널에 봇을 관리자로 추가하고 채널 id 사용)

### 2단계 — GitHub 저장소 만들기
1. github.com 로그인 → **New repository** → 이름 자유 (예: `crypto-news-bot`) → **Private** 권장
2. 이 폴더의 모든 파일 업로드:
   - `bot.py`
   - `requirements.txt`
   - `seen.json`
   - `.github/workflows/alert.yml`
   - `.github/workflows/daily.yml`

### 3단계 — Secrets 등록
저장소 → **Settings → Secrets and variables → Actions → New repository secret**

| 이름 | 값 |
|---|---|
| `TELEGRAM_BOT_TOKEN` | BotFather 토큰 |
| `TELEGRAM_CHAT_ID` | 본인 chat id |
| `CRYPTOPANIC_TOKEN` | (선택) cryptopanic.com 무료 토큰 |

### 4단계 — 동작 확인
저장소 → **Actions** 탭 → `crypto-news-alert` → **Run workflow** 클릭
→ 텔레그램에 메시지 오면 성공. 이후 자동 실행됨.

---

## 커스터마이징

- **속보 빈도**: `alert.yml`의 `cron: "*/15 * * * *"` 숫자 변경 (`*/30` = 30분)
- **요약 시간**: `daily.yml`의 `cron: "0 23 * * *"` (UTC 기준, KST는 +9시간)
- **키워드 추가/삭제**: `bot.py`의 `HIGH_PRIORITY_KW` 리스트 편집
- **소스 추가**: `bot.py`의 `RSS_SOURCES` 리스트에 `(이름, URL, 카테고리)` 추가

---

## 비용 / 한도

- GitHub Actions 무료: Private 저장소 월 2,000분. 15분 간격 실행 시 한 번에 ~1분 → 월 약 2,900회 × 1분 = 한도 초과 가능.
  - **권장**: Public 저장소로 만들면 Actions 무제한 무료. (봇 코드에 민감정보 없음, 비밀은 Secrets에만 저장되므로 안전)
  - 또는 간격을 `*/30`(30분)으로 늘리면 Private에서도 한도 내 운영.
- 텔레그램 / 모든 RSS: 완전 무료.

---

## 구조

```
bot.py              # 수집 → 필터 → 중복제거 → 텔레그램 발송 + news.json 생성
seen.json           # 이미 보낸 뉴스 ID 캐시 (자동 커밋, 중복 방지)
requirements.txt    # 의존성
docs/
  index.html        # 웹 대시보드 (GitHub Pages)
  news.json         # 대시보드 데이터 (봇이 15분마다 자동 갱신)
.github/workflows/
  alert.yml         # 15분마다 속보 + 대시보드 갱신
  daily.yml         # 매일 아침 요약
```

---

## 웹 대시보드 켜기 (GitHub Pages — 무료)

텔레그램과 별개로, 같은 데이터를 웹페이지로도 볼 수 있습니다.
Cloudflare는 필요 없습니다. 같은 저장소에서 끝납니다.

1. 저장소 → **Settings → Pages**
2. **Source**: `Deploy from a branch` 선택
3. **Branch**: `main` / 폴더 `/docs` 선택 → **Save**
4. 1~2분 뒤 주소 발급: `https://<본인아이디>.github.io/<저장소이름>/`

> ⚠️ 봇이 **최소 1회 실행**되어 `docs/news.json`이 실제 뉴스로 채워진 뒤에야
> 대시보드에 내용이 표시됩니다. 처음엔 "데이터 없음"이 정상입니다.
> Actions 탭에서 `crypto-news-alert`를 한 번 수동 실행하면 바로 채워집니다.

**대시보드 기능**
- 카테고리 필터 (연준/기관/규제/전쟁/거시/크립토), 🔴 우선신호만 보기
- 우선신호(연준·전쟁·ETF 등)는 빨간 글로우 바로 강조
- 5분마다 자동 새로고침 · 모바일 대응 · KST 시간 표시

---
