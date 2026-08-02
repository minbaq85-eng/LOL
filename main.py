import os
from collections import Counter, defaultdict
from typing import Any
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

RIOT_API_KEY = os.getenv("RIOT_API_KEY", "").strip()
RIOT_REGION = os.getenv("RIOT_REGION", "asia").strip()
RIOT_PLATFORM = os.getenv("RIOT_PLATFORM", "kr").strip()
DEFAULT_GAME_NAME = os.getenv("RIOT_GAME_NAME", "파이어애크헌터").strip()
DEFAULT_TAG_LINE = os.getenv("RIOT_TAG_LINE", "KR1").strip()

app = FastAPI(title="파이어애크헌터 원딜 코치 API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


def require_key() -> str:
    if not RIOT_API_KEY or not RIOT_API_KEY.startswith("RGAPI-"):
        raise HTTPException(
            status_code=500,
            detail="RIOT_API_KEY 환경변수가 없습니다. Render Environment에 API 키를 넣어주세요.",
        )
    return RIOT_API_KEY


async def riot_get(url: str) -> Any:
    headers = {"X-Riot-Token": require_key()}
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(url, headers=headers)

    if response.status_code == 403:
        raise HTTPException(status_code=403, detail="Riot API 키가 만료됐거나 잘못됐습니다.")
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="계정 또는 전적 정보를 찾지 못했습니다.")
    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="Riot API 호출 제한입니다. 잠시 후 다시 시도하세요.")
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=response.text)

    return response.json()


@app.get("/")
async def home():
    return FileResponse("static/index.html")


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "riot_key_loaded": bool(RIOT_API_KEY),
        "default_account": f"{DEFAULT_GAME_NAME}#{DEFAULT_TAG_LINE}",
    }


async def get_account(game_name: str, tag_line: str) -> dict[str, Any]:
    name = quote(game_name)
    tag = quote(tag_line)
    url = f"https://{RIOT_REGION}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{name}/{tag}"
    return await riot_get(url)


async def get_rank_by_puuid(puuid: str) -> dict[str, Any]:
    summoner_url = f"https://{RIOT_PLATFORM}.api.riotgames.com/lol/summoner/v4/summoners/by-puuid/{puuid}"
    summoner = await riot_get(summoner_url)

    # Riot API is moving many player-facing lookups to PUUID.
    # Some Summoner-V4 responses no longer include the old encrypted summoner id,
    # so use the League-V4 PUUID endpoint for ranked entries.
    league_url = f"https://{RIOT_PLATFORM}.api.riotgames.com/lol/league/v4/entries/by-puuid/{puuid}"
    entries = await riot_get(league_url)
    solo = next((e for e in entries if e.get("queueType") == "RANKED_SOLO_5x5"), None)
    return {"summoner": summoner, "solo_rank": solo}


async def get_match_ids(puuid: str, count: int) -> list[str]:
    url = (
        f"https://{RIOT_REGION}.api.riotgames.com/lol/match/v5/matches/by-puuid/"
        f"{puuid}/ids?queue=420&type=ranked&start=0&count={count}"
    )
    return await riot_get(url)


async def get_match(match_id: str) -> dict[str, Any]:
    url = f"https://{RIOT_REGION}.api.riotgames.com/lol/match/v5/matches/{match_id}"
    return await riot_get(url)


def safe_div(a: float, b: float) -> float:
    return round(a / b, 2) if b else 0


def analyze_matches(puuid: str, matches: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    champion_counter = Counter()
    champion_wins = Counter()
    losses_reason = Counter()
    totals = defaultdict(float)

    for match in matches:
        info = match.get("info", {})
        game_minutes = max(info.get("gameDuration", 0) / 60, 1)
        participant = next((p for p in info.get("participants", []) if p.get("puuid") == puuid), None)
        if not participant:
            continue

        champ = participant.get("championName", "Unknown")
        win = bool(participant.get("win"))
        kills = participant.get("kills", 0)
        deaths = participant.get("deaths", 0)
        assists = participant.get("assists", 0)
        cs = participant.get("totalMinionsKilled", 0) + participant.get("neutralMinionsKilled", 0)
        damage = participant.get("totalDamageDealtToChampions", 0)
        vision = participant.get("visionScore", 0)
        gold = participant.get("goldEarned", 0)

        champion_counter[champ] += 1
        champion_wins[champ] += int(win)
        totals["games"] += 1
        totals["wins"] += int(win)
        totals["kills"] += kills
        totals["deaths"] += deaths
        totals["assists"] += assists
        totals["cs"] += cs
        totals["damage"] += damage
        totals["vision"] += vision

        cs_min = safe_div(cs, game_minutes)
        dmg_min = safe_div(damage, game_minutes)
        kda = round((kills + assists) / max(deaths, 1), 2)

        if not win:
            if deaths >= 7:
                losses_reason["데스가 많은 경기"] += 1
            if cs_min < 6.0:
                losses_reason["CS 수급 부족"] += 1
            if damage < 16000:
                losses_reason["한타 딜량 부족"] += 1
            if vision < 12:
                losses_reason["시야/안전 동선 부족"] += 1

        rows.append(
            {
                "matchId": match.get("metadata", {}).get("matchId", ""),
                "champion": champ,
                "win": win,
                "kills": kills,
                "deaths": deaths,
                "assists": assists,
                "kda": kda,
                "cs": cs,
                "csPerMin": cs_min,
                "damage": damage,
                "damagePerMin": dmg_min,
                "vision": vision,
                "gold": gold,
                "gameMinutes": round(game_minutes, 1),
            }
        )

    games = int(totals["games"])
    champions = [
        {
            "champion": champ,
            "games": games_count,
            "wins": champion_wins[champ],
            "winRate": round(champion_wins[champ] / games_count * 100, 1),
        }
        for champ, games_count in champion_counter.most_common()
    ]

    avg_deaths = safe_div(totals["deaths"], games)
    avg_cs_min = safe_div(sum(r["csPerMin"] for r in rows), games)
    avg_dmg_min = safe_div(sum(r["damagePerMin"] for r in rows), games)

    missions = []
    if avg_deaths >= 6:
        missions.append("다음 3게임 목표: 데스 5회 이하로 줄이기")
    if avg_cs_min < 6.5:
        missions.append("10분 CS 65개 이상을 1순위 목표로 잡기")
    if avg_dmg_min < 650:
        missions.append("한타 시작 전 생존 위치 확보 후 궁극기 각 보기")
    if not missions:
        missions.append("현재 흐름 유지: 20분 이후 혼자 강 건너지 않기")
    missions.append("미스포춘은 라인전 견제보다 첫 용 전투 포지션을 우선 체크")

    return {
        "summary": {
            "games": games,
            "wins": int(totals["wins"]),
            "losses": games - int(totals["wins"]),
            "winRate": round(totals["wins"] / games * 100, 1) if games else 0,
            "avgKda": round((totals["kills"] + totals["assists"]) / max(totals["deaths"], 1), 2),
            "avgDeaths": avg_deaths,
            "avgCsPerMin": avg_cs_min,
            "avgDamagePerMin": avg_dmg_min,
        },
        "champions": champions,
        "lossReasons": [{"reason": k, "count": v} for k, v in losses_reason.most_common(5)],
        "matches": rows,
        "missions": missions[:3],
    }


@app.get("/api/profile")
async def profile(
    game_name: str = Query(DEFAULT_GAME_NAME),
    tag_line: str = Query(DEFAULT_TAG_LINE),
):
    account = await get_account(game_name, tag_line)
    rank = await get_rank_by_puuid(account["puuid"])
    return {
        "riotId": f"{account.get('gameName', game_name)}#{account.get('tagLine', tag_line)}",
        "puuid": account["puuid"],
        "rank": rank["solo_rank"],
        "confirmedBase": {
            "mainPosition": "원딜",
            "recentMainChampion": "Miss Fortune",
            "manualRankMemo": "사용자 확인: 실버 III 55 LP",
        },
    }


@app.get("/api/analyze")
async def analyze(
    game_name: str = Query(DEFAULT_GAME_NAME),
    tag_line: str = Query(DEFAULT_TAG_LINE),
    count: int = Query(20, ge=1, le=100),
):
    account = await get_account(game_name, tag_line)
    rank = await get_rank_by_puuid(account["puuid"])
    match_ids = await get_match_ids(account["puuid"], count)
    matches = [await get_match(match_id) for match_id in match_ids]
    analysis = analyze_matches(account["puuid"], matches)
    return {
        "riotId": f"{account.get('gameName', game_name)}#{account.get('tagLine', tag_line)}",
        "rank": rank["solo_rank"],
        "analysis": analysis,
    }
