#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CRYPTO NEWS -> TELEGRAM BOT
무료 / 완전 자동 / GitHub Actions 실행용

두 가지 모드:
  python bot.py alert    -> 속보 모드 (15분마다, 신규 중요 뉴스만 즉시 발송)
  python bot.py daily    -> 일일 요약 모드 (하루 1회, 24시간 누적 요약)

필요한 환경변수 (GitHub Secrets):
  TELEGRAM_BOT_TOKEN   - @BotFather 에서 발급
  TELEGRAM_CHAT_ID     - 본인/채널 chat id
  CRYPTOPANIC_TOKEN    - (선택) cryptopanic.com 무료 API 토큰. 없으면 RSS만 사용
"""

import os
import sys
import json
import time
import html
import hashlib
from datetime import datetime, timezone, timedelta

import requests
import feedparser

# ----------------------------------------------------------------------------
# 설정
# ----------------------------------------------------------------------------
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
CRYPTOPANIC_TOKEN = os.environ.get("CRYPTOPANIC_TOKEN", "")

SEEN_FILE = "seen.json"        # 중복 방지 캐시 (repo에 커밋됨)
NEWS_JSON = "docs/news.json"   # 웹 대시보드가 읽는 데이터 파일
MAX_SEEN = 1500                # 캐시 최대 보관 개수
KST = timezone(timedelta(hours=9))

# RSS 소스: (이름, URL, 카테고리)
RSS_SOURCES = [
    # --- 크립토 전문 매체 ---
    ("Cointelegraph", "https://cointelegraph.com/rss", "CRYPTO"),
    ("CoinDesk",      "https://www.coindesk.com/arc/outboundfeeds/rss/", "CRYPTO"),
    ("Decrypt",       "https://decrypt.co/feed", "CRYPTO"),
    ("Bitcoin.com",   "https://news.bitcoin.com/feed/", "CRYPTO"),
    ("The Block",     "https://www.theblock.co/rss.xml", "CRYPTO"),
    # --- 연준 / 거시 ---
    ("Fed Press",     "https://www.federalreserve.gov/feeds/press_all.xml", "FED"),
    ("Fed Monetary",  "https://www.federalreserve.gov/feeds/press_monetary.xml", "FED"),
    # --- 거시 / 정치 / 전쟁 (구글뉴스 RSS = 무료, 키워드 기반) ---
    ("Macro-CPI",     "https://news.google.com/rss/search?q=CPI+inflation+OR+jobs+report+when:1d&hl=en-US&gl=US&ceid=US:en", "MACRO"),
    ("Geopolitics",   "https://news.google.com/rss/search?q=(war+OR+conflict+OR+sanctions+OR+strike)+(market+OR+oil+OR+crude)+when:1d&hl=en-US&gl=US&ceid=US:en", "WAR"),
    ("Crypto-Policy", "https://news.google.com/rss/search?q=(SEC+OR+ETF+OR+regulation)+(bitcoin+OR+crypto)+when:1d&hl=en-US&gl=US&ceid=US:en", "POLICY"),
    ("Institutional", "https://news.google.com/rss/search?q=(BlackRock+OR+MicroStrategy+OR+ETF+OR+whale)+bitcoin+when:1d&hl=en-US&gl=US&ceid=US:en", "INSTITUTIONAL"),
]

# 중요도 키워드 (속보 발송 트리거) - 소문자 매칭
HIGH_PRIORITY_KW = [
    # 연준 / 금리
    "fomc", "rate cut", "rate hike", "interest rate", "powell", "warsh",
    "fed ", "federal reserve", "cpi", "inflation", "jobs report", "pce",
    "basis point", "monetary policy", "quantitative",
    # 기관 / 자금흐름
    "etf", "blackrock", "microstrategy", "strategy ", "whale", "outflow",
    "inflow", "spot bitcoin", "grayscale", "fidelity", "institutional",
    "treasury", "saylor",
    # 규제 / 정치
    "sec ", "lawsuit", "ban", "regulation", "approve", "executive order",
    "white house", "congress", "tariff", "legislation",
    # 전쟁 / 지정학
    "war", "missile", "strike", "invasion", "sanction", "conflict",
    "ceasefire", "nuclear", "attack", "military",
    # 시장 급변
    "crash", "surge", "all-time high", "ath", "plunge", "liquidation",
    "halt", "halving", "record high",
]

# 카테고리별 이모지 라벨
CAT_LABEL = {
    "CRYPTO": "🪙 크립토",
    "FED": "🏛 연준/FOMC",
    "MACRO": "📊 거시지표",
    "WAR": "⚔️ 지정학/전쟁",
    "POLICY": "⚖️ 규제/정치",
    "INSTITUTIONAL": "🐋 기관/자금흐름",
}


# ----------------------------------------------------------------------------
# 유틸
# ----------------------------------------------------------------------------
def log(msg):
    print(f"[{datetime.now(KST):%H:%M:%S}] {msg}", flush=True)


def load_seen():
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"ids": [], "buffer": []}


def save_seen(seen):
    seen["ids"] = seen["ids"][-MAX_SEEN:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(seen, f, ensure_ascii=False, indent=0)


def item_id(title, link):
    return hashlib.md5((title + link).encode("utf-8")).hexdigest()[:16]


def is_high_priority(title):
    t = title.lower()
    return any(kw in t for kw in HIGH_PRIORITY_KW)


def clean(text):
    return html.escape(text.strip()) if text else ""


def write_dashboard_json(seen):
    """웹 대시보드용 news.json 생성 (최근 24시간, 카테고리 정보 포함)"""
    import os as _os
    buf = seen.get("buffer", [])
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = []
    for it in buf:
        try:
            ts = datetime.fromisoformat(it["ts"])
        except Exception:
            continue
        if ts < cutoff:
            continue
        rows.append({
            "title": it["title"],
            "link": it["link"],
            "source": it["source"],
            "cat": it["cat"],
            "label": CAT_LABEL.get(it["cat"], it["cat"]),
            "high": is_high_priority(it["title"]) or it["cat"] in ("FED", "WAR", "POLICY", "INSTITUTIONAL"),
            "ts": it["ts"],
        })
    rows.sort(key=lambda r: r["ts"], reverse=True)
    out = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "count": len(rows),
        "items": rows[:120],
    }
    _os.makedirs(_os.path.dirname(NEWS_JSON), exist_ok=True)
    with open(NEWS_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    log(f"대시보드 JSON 작성: {len(rows)}건")


# ----------------------------------------------------------------------------
# 뉴스 수집
# ----------------------------------------------------------------------------
def fetch_rss():
    items = []
    for name, url, cat in RSS_SOURCES:
        try:
            d = feedparser.parse(url, request_headers={"User-Agent": "Mozilla/5.0"})
            for e in d.entries[:15]:
                title = e.get("title", "").strip()
                link = e.get("link", "").strip()
                if not title or not link:
                    continue
                items.append({
                    "title": title,
                    "link": link,
                    "source": name,
                    "cat": cat,
                    "id": item_id(title, link),
                })
            log(f"  {name}: {len(d.entries)} entries")
        except Exception as ex:
            log(f"  {name}: ERROR {ex}")
    return items


def fetch_cryptopanic():
    if not CRYPTOPANIC_TOKEN:
        return []
    items = []
    try:
        url = ("https://cryptopanic.com/api/v1/posts/"
               f"?auth_token={CRYPTOPANIC_TOKEN}&public=true&kind=news&filter=important")
        r = requests.get(url, timeout=20)
        data = r.json()
        for p in data.get("results", [])[:20]:
            title = p.get("title", "").strip()
            link = p.get("url", "").strip()
            if not title or not link:
                continue
            items.append({
                "title": title,
                "link": link,
                "source": "CryptoPanic",
                "cat": "CRYPTO",
                "id": item_id(title, link),
            })
        log(f"  CryptoPanic: {len(items)} items")
    except Exception as ex:
        log(f"  CryptoPanic: ERROR {ex}")
    return items


# ----------------------------------------------------------------------------
# 텔레그램 발송
# ----------------------------------------------------------------------------
def send_telegram(text):
    if not BOT_TOKEN or not CHAT_ID:
        log("!! BOT_TOKEN / CHAT_ID 미설정 - 발송 건너뜀")
        print("----- 미리보기 -----")
        print(text)
        return False
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, data=payload, timeout=20)
        ok = r.json().get("ok", False)
        if not ok:
            log(f"!! 텔레그램 응답: {r.text[:200]}")
        return ok
    except Exception as ex:
        log(f"!! 텔레그램 ERROR {ex}")
        return False


def format_item(it):
    label = CAT_LABEL.get(it["cat"], it["cat"])
    return f'{label} | <b>{it["source"]}</b>\n{clean(it["title"])}\n🔗 {it["link"]}'


# ----------------------------------------------------------------------------
# 모드: 속보
# ----------------------------------------------------------------------------
def run_alert():
    log("=== 속보 모드 시작 ===")
    seen = load_seen()
    seen_ids = set(seen["ids"])

    items = fetch_rss() + fetch_cryptopanic()
    new_high = []
    for it in items:
        if it["id"] in seen_ids:
            continue
        seen_ids.add(it["id"])
        seen["ids"].append(it["id"])
        # 일일요약용 버퍼에 신규 항목 모두 적재
        seen["buffer"].append({**it, "ts": datetime.now(timezone.utc).isoformat()})
        # 연준/전쟁/규제/기관 카테고리이거나 키워드 매칭 시 속보
        if it["cat"] in ("FED", "WAR", "POLICY", "INSTITUTIONAL") or is_high_priority(it["title"]):
            new_high.append(it)

    log(f"신규 속보 {len(new_high)}건")
    sent = 0
    for it in new_high[:10]:   # 1회 실행당 최대 10건 (스팸 방지)
        header = "🚨 <b>속보</b>\n\n"
        if send_telegram(header + format_item(it)):
            sent += 1
            time.sleep(1)

    save_seen(seen)
    write_dashboard_json(seen)
    log(f"=== 발송 {sent}건 완료 ===")


# ----------------------------------------------------------------------------
# 모드: 일일 요약
# ----------------------------------------------------------------------------
def run_daily():
    log("=== 일일 요약 모드 시작 ===")
    seen = load_seen()
    buf = seen.get("buffer", [])
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    recent = []
    for it in buf:
        try:
            ts = datetime.fromisoformat(it["ts"])
            if ts >= cutoff:
                recent.append(it)
        except Exception:
            continue

    if not recent:
        log("24시간 내 항목 없음")
        seen["buffer"] = []
        save_seen(seen)
        return

    # 카테고리별 그룹핑
    by_cat = {}
    for it in recent:
        by_cat.setdefault(it["cat"], []).append(it)

    today = datetime.now(KST).strftime("%Y-%m-%d")
    lines = [f"📰 <b>비트코인 데일리 브리핑</b>  ({today} KST)",
             f"지난 24시간 · 총 {len(recent)}건\n"]

    order = ["FED", "INSTITUTIONAL", "POLICY", "WAR", "MACRO", "CRYPTO"]
    for cat in order:
        if cat not in by_cat:
            continue
        lines.append(f"\n<b>{CAT_LABEL.get(cat, cat)}</b>")
        for it in by_cat[cat][:6]:
            lines.append(f'• <a href="{it["link"]}">{clean(it["title"])[:90]}</a>')

    text = "\n".join(lines)
    # 텔레그램 4096자 제한 대응 분할
    for chunk in split_message(text, 3800):
        send_telegram(chunk)
        time.sleep(1)

    # 요약 발송 후 버퍼 비움
    seen["buffer"] = []
    save_seen(seen)
    log("=== 일일 요약 발송 완료 ===")


def split_message(text, limit):
    lines = text.split("\n")
    chunks, cur = [], ""
    for ln in lines:
        if len(cur) + len(ln) + 1 > limit:
            chunks.append(cur)
            cur = ln
        else:
            cur = cur + "\n" + ln if cur else ln
    if cur:
        chunks.append(cur)
    return chunks


# ----------------------------------------------------------------------------
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "alert"
    if mode == "daily":
        run_daily()
    else:
        run_alert()
