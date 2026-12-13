import os
import re
import time
from functools import lru_cache
from typing import Literal

import httpx
import psycopg
from pydantic import BaseModel, Field, model_validator

from .catalog import ALIASES, REGIONS
from .concepts import GROUPS, vector

PROVIDERS = {
    "Gemini": ("GEMINI", "gemini-3.5-flash-lite"),
    "OpenAI": ("OPENAI", "gpt-4.1-mini"),
    "Claude": ("ANTHROPIC", "claude-haiku-4-5"),
}


def available():
    return [
        p
        for p, (env, _) in PROVIDERS.items()
        if os.getenv(env + "_API_KEY", "").strip()
    ]


class Slots(BaseModel):
    terms: list[str] = Field(default_factory=list, max_length=10)
    region: str = ""
    district: str = ""
    k: int = Field(default=-1, ge=-1, le=3)
    cap: int = Field(default=0, ge=0, le=100000)
    time: str = Field(default="", pattern=r"^$|^(?:[01]\d|2[0-3]):[0-5]\d$")
    weekend: bool = False
    free: bool = False
    sleep: bool = False


class Request(Slots):
    q: str = Field(default="", max_length=160)
    provider: Literal["일반", "Gemini", "OpenAI", "Claude"] = "일반"
    regions: list[str] = Field(default_factory=list, max_length=len(REGIONS))
    ids: list[str] | None = Field(default=None, max_length=1000)
    order: Literal["추천순", "이름순", "기준일순", "거리순"] = "추천순"
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    radius: int | None = Field(None, ge=1, le=100)
    offset: int = Field(0, ge=0)

    @model_validator(mode="after")
    def pair(self):
        if (
            (self.lat is None) != (self.lng is None)
            or (self.radius or self.order == "거리순")
            and self.lat is None
        ):
            raise ValueError("현재 위치 필요")
        return self


def extract(q, provider, client):
    env, default = PROVIDERS[provider]
    key = os.environ[env + "_API_KEY"].strip()
    model = os.getenv(env + "_MODEL") or default
    prompt = (
        """한국 공공시설 질문의 조건만 JSON으로 출력. 추측 금지. 키와 기본값은
    {"terms":[],"region":"","district":"","k":-1,"cap":0,"time":"","weekend":false,"free":false,"sleep":false}.
    terms는 실제 일치해야 하는 시설명이나 활동 단어(예: 배드민턴), 지역과 조건 제외. 검색 내용이 없으면 원문 유지.
    region은 정식 시도명, district는 시군구, k는 공원0 모임공간1 휴양림2 운동기구3, cap은 최소 모임인원,
    time은 HH:MM, weekend는 주말, free는 무료, sleep은 숙박 가능. 질문: """
        + q
    )
    if provider == "Gemini":
        r = client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            },
        )
        content = r.raise_for_status().json()["candidates"][0]["content"]["parts"][-1][
            "text"
        ]
    else:
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        if provider == "Claude":
            r = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={**payload, "max_tokens": 512},
            )
            content = r.raise_for_status().json()["content"][0]["text"]
        else:
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json={**payload, "response_format": {"type": "json_object"}},
            )
            content = r.raise_for_status().json()["choices"][0]["message"]["content"]
    slots = Slots.model_validate_json(
        content.strip().removeprefix(chr(96) * 3 + "json").removesuffix(chr(96) * 3)
    )
    if slots == Slots():
        raise ValueError("조건 없음")
    return slots


def parse(q):
    s = Slots(
        free=bool(re.search("무료|공짜", q)),
        sleep=bool(re.search("숙박|1박", q)),
        weekend=bool(re.search("주말|토요일|일요일", q)),
    )
    q = (
        q.replace("열 명", "10명")
        .replace("두 시", "2시")
        .replace("걷기 머신", "걷기머신")
    )
    m = re.search(r"(\d+)\s*(명|인)", q)
    if m:
        s.cap = min(100000, int(m[1]))
        q = q.replace(m[0], " ")
    m = re.search(r"(오후|오전|저녁)?\s*(\d{1,2})(?:시|:)(\d\d)?", q)
    if m:
        hour = int(m[2])
        if m[1]:
            hour = hour % 12 + (12 if m[1] != "오전" else 0)
        s.time = f"{hour:02}:{m[3] or '00'}"
        q = q.replace(m[0], " ")
    q = re.sub(
        "무료로?|공짜로?|1박|숙박|가능한|가능|찾아줘|추천해줘|할 수 있는|가볍게|근처|주말|평일|토요일|일요일|이상|있는|모일|운동할|쓸 수|칠 만한",
        " ",
        q,
    )
    for t in q.split():
        t = re.sub("(에서|으로|하고|이나|에|을|를|할|로)$", "", t)
        if not t or t in [
            "곳",
            "장소",
            "시설",
            "이",
            "공간",
            "좀",
            "추천",
            "만한",
            "칠",
            "가",
            "오후",
            "오전",
        ]:
            continue
        if t in ALIASES or t in REGIONS:
            s.region = ALIASES.get(t, t)
        elif t in ["공원", "모임", "휴양림", "자연휴양림", "운동기구", "운동", "산책"]:
            s.k = {
                "공원": 0,
                "모임": 1,
                "휴양림": 2,
                "자연휴양림": 2,
                "운동기구": 3,
                "운동": 3,
                "산책": 0,
            }[t]
        elif (
            t.endswith(("구", "시", "군"))
            and len(t) > 1
            and not t.endswith(
                ("기구", "탁구", "축구", "농구", "야구", "족구", "배구", "입구", "출구")
            )
        ):
            s.district = t
        else:
            s.terms.append(t)
    return s


@lru_cache(maxsize=128)
def cached_slots(q, provider, window):
    """Retain only successful extractions for pagination within a five-minute window."""
    with httpx.Client(timeout=12) as client:
        return extract(q, provider, client)


def search(req):
    q = req.q.strip()
    s = parse(q)
    fallback = False
    if q and req.provider != "일반":
        try:
            ai = cached_slots(
                q, req.provider, int(time.monotonic() // 300)
            ).model_copy()
            ai.free |= s.free
            ai.sleep |= s.sleep
            ai.weekend |= s.weekend
            ai.cap = s.cap or ai.cap
            ai.time = s.time or ai.time
            ai.region = s.region or ai.region
            ai.district = s.district or ai.district
            s = ai
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
        ):
            fallback = True

    cond, params = [], {}

    def add(sql, **values):
        cond.append(sql)
        params.update(values)

    k = req.k if req.k >= 0 else s.k
    region = req.region or ALIASES.get(s.region, s.region)
    district = req.district or s.district
    if k >= 0:
        add("(doc->>'k')::int=%(k)s", k=k)
    if req.regions:
        add("doc->>'region'=ANY(%(regs)s::text[])", regs=req.regions)
    elif region:
        add("doc->>'region'=%(reg)s", reg=region)
    if district:
        add(
            "(doc->>'district'=%(dist)s OR %(dist)s=ANY(string_to_array(doc->>'addr',' ')))",
            dist=district,
        )
    if req.ids is not None:
        add("id=ANY(%(ids)s::text[])", ids=req.ids)
    if req.free or s.free:
        add("(doc->>'free')::boolean")
    if req.sleep or s.sleep:
        add("(doc->>'sleep')::boolean")
        if req.free or s.free:
            add("FALSE")
    if req.cap or s.cap:
        add("doc->>'k'='1' AND (doc->>'cap')::int >= %(cap)s", cap=req.cap or s.cap)
    weekend = req.weekend if req.time else req.weekend or s.weekend
    if req.time or s.time or weekend:
        a, b = [f"doc->'times'->{int(weekend)}->>{j}" for j in (0, 1)]
        add(f"({a})<>'' AND ({b})<>'' AND ({a})<>({b})")
        if req.time or s.time:
            add(
                f"""(CASE WHEN ({a})<({b}) THEN ({a})<=%(t)s AND %(t)s<({b})
                ELSE ({a})<=%(t)s OR %(t)s<({b}) END)""",
                t=req.time or s.time,
            )
        for day in ("토", "일"):
            if day + "요일" in q:
                add(
                    f"NOT (doc->>'closed' ~ %(day{day})s)",
                    **{"day" + day: f"(^|[+, /]){day}(요일)?($|[+, /])"},
                )
    terms = [t.lower().strip() for t in s.terms + req.terms if t.strip()]
    for i, t in enumerate(terms):
        variants = next((g for g in GROUPS if t in g), (t,))
        patterns = [
            "%" + v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            for v in variants
        ]
        add(f"words LIKE ANY(%(w{i})s::text[])", **{f"w{i}": patterns})
    distance = "NULL::int"
    if req.lat is not None:
        origin = "ST_SetSRID(ST_MakePoint(%(lng)s,%(lat)s),4326)::geography"
        params.update(lat=req.lat, lng=req.lng)
        distance = f"round(ST_Distance(point,{origin}))::int"
        if req.radius:
            add(f"ST_DWithin(point,{origin},%(m)s)", m=req.radius * 1000)
    rank = "priority"
    if terms:
        rank = "(lower(doc->>'name')=%(q)s) DESC, (concepts <#> %(v)s::vector),similarity(doc->>'name',%(q)s) DESC,priority"
        params["v"] = str(vector(" ".join(terms)))
        params["q"] = " ".join(terms)
    order = {
        "추천순": rank,
        "이름순": "doc->>'name'",
        "거리순": "distance NULLS LAST",
        "기준일순": "doc->>'date' DESC",
    }[req.order]
    sql = f"""SELECT doc,{distance} distance,count(*) OVER() FROM venues
        WHERE {" AND ".join(cond) or "TRUE"} ORDER BY {order},id LIMIT 12 OFFSET %(offset)s"""
    with psycopg.connect() as db:
        rows = db.execute(sql, {**params, "offset": req.offset}).fetchall()
    return {
        "items": [dict(r, distance=d) for r, d, _ in rows],
        "total": rows[0][2] if rows else 0,
        "fallback": fallback,
        "slots": s.model_dump(),
    }
