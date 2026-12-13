"""Four public standards -> validated, replaceable snapshot."""

import csv
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import unquote

import httpx
import psycopg
from psycopg.types.json import Jsonb

from .concepts import vector

SOURCES = [
    (
        "도시공원정보",
        "cty_park_info",
        "manageNo parkNm parkSe rdnmadr lnmadr latitude longitude parkAr mvmFclty amsmtFclty cnvnncFclty cltrFclty etcFclty appnNtfcDate institutionNm phoneNumber referenceDate insttCode insttNm",
    ),
    (
        "공공시설개방정보",
        "pblfclt_opn_info",
        "openFcltyNm openLcNm openFcltyType rstde weekdayOperOpenHhmm weekdayOperColseHhmm wkendOperOpenHhmm wkendOperCloseHhmm pchrgUseYn useStdrTime rntfee excessUseUnitTime excessRntfee aceptncPosblCo ar etcFclty sbscrptnMthSe fcltyPicInfo rdnmadr lnmadr institutionNm chrgDeptNm phoneNumber homepageUrl latitude longitude referenceDate insttCode insttNm",
    ),
    (
        "휴양림",
        "rcrfrst",
        "rcrfrstNm ctprvnNm rcrfrstType rcrfrstAr aceptncCo admfee stayngPosblYn mainFcltyNm rdnmadr institutionNm telephoneNumber homepageUrl latitude longitude referenceDate insttCode insttNm",
    ),
    (
        "실외운동기구설치정보",
        "outdoor_exercise_eqmt",
        "instlPlcNm ctpvNm sggNm lctnRoadNmAddr lctnLotnoAddr lat lot sprtgdNm sprtgdQty mngInstNm mngInstTelno dataCrtrYmd insttCode insttNm",
    ),
]
HEADERS = [
    "관리번호 공원명 공원구분 소재지도로명주소 소재지지번주소 위도 경도 공원면적 공원보유시설(운동시설) 공원보유시설(유희시설) 공원보유시설(편익시설) 공원보유시설(교양시설) 공원보유시설(기타시설) 지정고시일 관리기관명 전화번호 데이터기준일자 제공기관코드 제공기관명",
    "개방시설명 개방장소명 개방시설유형구분 휴관일 평일운영시작시각 평일운영종료시각 주말운영시작시각 주말운영종료시각 유료사용여부 사용기준시간 사용료 초과사용단위시간 초과사용료 수용가능인원수 면적 부대시설정보 신청방법구분 시설사진정보 소재지도로명주소 소재지지번주소 관리기관명 담당부서명 사용안내전화번호 홈페이지주소 위도 경도 데이터기준일자 제공기관코드 제공기관명",
    "휴양림명 시도명 휴양림구분 휴양림면적 수용인원수 입장료 숙박가능여부 주요시설명 소재지도로명주소 관리기관명 휴양림전화번호 홈페이지주소 위도 경도 데이터기준일자 제공기관코드 제공기관명",
    "설치장소명 시도명 시군구명 소재지도로명주소 소재지지번주소 위도 경도 운동기구명 운동기구수량 관리기관명 관리기관전화번호 데이터기준일자 제공기관코드 제공기관명",
]
REGIONS = [
    "서울특별시",
    "부산광역시",
    "대구광역시",
    "인천광역시",
    "광주광역시",
    "대전광역시",
    "울산광역시",
    "세종특별자치시",
    "경기도",
    "강원특별자치도",
    "충청북도",
    "충청남도",
    "전북특별자치도",
    "전라남도",
    "경상북도",
    "경상남도",
    "제주특별자치도",
    "전남광주통합특별시",
]
ALIASES = dict(
    zip(
        [
            "서울",
            "부산",
            "대구",
            "인천",
            "광주",
            "대전",
            "울산",
            "세종",
            "경기",
            "강원",
            "충북",
            "충남",
            "전북",
            "전남",
            "경북",
            "경남",
            "제주",
        ],
        REGIONS,
    )
)
ALIASES.update(강원도=REGIONS[9], 전라북도=REGIONS[12], 제주도=REGIONS[16])
FEATURED = [
    "응봉공원",
    "가락본동주민센터 회의실",
    "칼봉산자연휴양림",
    "효창공원",
    "창전동행정복지센터 중회의실",
    "북악산청소년체험의숲",
    "솔밭근린공원",
    "호법면 체육공원내 체육관",
    "밀양도래재자연휴양림",
]


def csv_rows(k):
    path = Path(os.getenv("DATA_DIR", "data")) / f"전국{SOURCES[k][0]}표준데이터.csv"
    for enc in ("utf-8-sig", "cp949"):
        try:
            with path.open(encoding=enc, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            if enc == "cp949":
                raise


def api_rows(k, client, key):
    _, slug, fields = SOURCES[k]
    url = f"https://api.data.go.kr/openapi/tn_pubr_public_{slug}_api"
    mapping = dict(zip(fields.lower().split(), HEADERS[k].split(), strict=True))
    rows, seen, total = [], set(), None
    for page in range(1, 2001):
        response = client.get(
            url,
            params={
                "serviceKey": unquote(key),
                "pageNo": page,
                "numOfRows": 500,
                "type": "json",
            },
        )
        response.raise_for_status()
        payload = response.json()["response"]
        if str(payload["header"]["resultCode"]) not in ("00", "0", "0000"):
            raise ValueError("공공데이터 응답 오류")
        body = payload["body"]
        batch = body["items"]
        if isinstance(batch, dict):
            batch = batch["item"]
        digest = hashlib.sha256(json.dumps(batch, sort_keys=True).encode()).digest()
        if not isinstance(batch, list) or not batch or digest in seen:
            raise ValueError("빈 페이지 또는 반복 페이지")
        seen.add(digest)
        if total is None:
            total = int(body["totalCount"])
        if int(body["totalCount"]) != total or len(rows) + len(batch) > total:
            raise ValueError("수집 중 데이터 건수 변경")
        for record in batch:
            source = {s.lower().replace("_", ""): v for s, v in record.items()}
            if "weekdayoperclosehhmm" in source:
                source["weekdayopercolsehhmm"] = source["weekdayoperclosehhmm"]
            rows.append({v: source.get(s) for s, v in mapping.items()})
        if len(rows) == total:
            return rows
    raise ValueError("수집 한도 초과")


def normalize(k, raw):
    def get(s):
        return str(raw[s]).strip() if raw.get(s) is not None else ""

    name = get(["공원명", "개방시설명", "휴양림명", "설치장소명"][k])
    addr = get("소재지도로명주소") or get("소재지지번주소")
    if not name or not addr:
        raise ValueError("시설명 또는 주소 누락")
    parts = addr.split()
    region = next(
        (v for x in (get("시도명"), parts[0]) if (v := ALIASES.get(x, x)) in REGIONS),
        "지역 미확인",
    )
    district = get("시군구명") or (parts[1] if len(parts) > 1 else "")
    try:
        lat, lng = float(get("위도")), float(get("경도"))
        if not (33 <= lat <= 38.9 and 124.5 <= lng <= 132):
            raise ValueError
    except ValueError:
        lat = lng = None
    cost = get("사용료") or get("입장료")
    free = (
        k == 1 and get("유료사용여부") == "N" and cost in {"", "0", "무료", "0:00"}
    ) or (k == 2 and cost in {"무료", "0", "N", "없음"})
    if not free and cost in {"0", "0원", "0:00"}:
        cost = ""
    items = list(
        dict.fromkeys(
            t.strip()
            for s in raw
            if s
            and (
                s.startswith("공원보유시설")
                or s in ("부대시설정보", "주요시설명", "운동기구명")
            )
            for t in get(s).split("+")
            if t.strip()
        )
    )
    cap = get("수용가능인원수") or get("수용인원수")
    kind = (
        get(["공원구분", "개방시설유형구분", "휴양림구분", "운동기구명"][k])
        if k != 3
        else "실외운동기구"
    )
    identity = [
        k,
        get("제공기관코드"),
        get("관리번호"),
        name,
        addr,
        get("개방장소명"),
        kind,
        lat,
        lng,
    ]
    uid = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()[
        :32
    ]
    return {
        "id": uid,
        "k": k,
        "name": name,
        "addr": addr,
        "region": region,
        "district": district,
        "kind": kind,
        "lat": lat,
        "lng": lng,
        "items": items,
        "free": free,
        "cost": cost,
        "cap": int(cap) if cap.isdecimal() and len(cap) < 8 else 0,
        "sleep": get("숙박가능여부") == "Y",
        "closed": get("휴관일"),
        "times": [
            [get(d + "운영시작시각"), get(d + "운영종료시각")] for d in ("평일", "주말")
        ],
        "duration": get("사용기준시간"),
        "org": get("관리기관명") or get("제공기관명"),
        "date": get("데이터기준일자"),
        "tel": get("전화번호")
        or get("휴양림전화번호")
        or get("관리기관전화번호")
        or get("사용안내전화번호"),
    }


def snapshot(groups):
    result = {}
    for k, rows in enumerate(groups):
        if not rows:
            raise ValueError("데이터 없음")
        for raw in rows:
            r = normalize(k, raw)
            result.setdefault(r["id"], []).append((r, raw))
    for uid, group in result.items():
        if len(group) > 1 and group[0][0]["k"] == 1:
            variants = {}
            for row, raw in group:
                offer = [
                    row[x]
                    for x in (
                        "free",
                        "cost",
                        "cap",
                        "times",
                        "closed",
                        "duration",
                        "items",
                    )
                ]
                variant = hashlib.sha256(
                    (uid + json.dumps(offer)).encode()
                ).hexdigest()[:32]
                row["id"] = variant
                variants.setdefault(variant, []).append((row, raw))
            for variant, records in variants.items():
                yield entry(variant, records)
        else:
            yield entry(uid, group)


def entry(uid, group):
    # Never combine fields from different records. Preserve every source row.
    r = max(
        group, key=lambda pair: (pair[0]["date"], json.dumps(pair[0], sort_keys=True))
    )[0]
    if r["k"] == 3:
        r["items"] = sorted({x for row, _ in group for x in row["items"]})
    words = " ".join([r["name"], r["addr"], r["kind"], *r["items"]]).lower()
    rank = FEATURED.index(r["name"]) if r["name"] in FEATURED else 100
    if r["name"] == "응봉공원" and r["district"] != "용산구":
        rank = 100
    return (
        uid,
        Jsonb(r),
        Jsonb([x for _, x in group]),
        words,
        rank,
        r["lat"],
        r["lng"],
        str(vector(words)),
    )


def install(groups, origin):
    with psycopg.connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(812566)")
        previous = db.execute(
            "SELECT counts FROM refresh_state WHERE singleton"
        ).fetchone()
        counts = list(map(len, groups))
        if (
            len(counts) != 4
            or previous
            and any(n < old * 0.8 for n, old in zip(counts, previous[0]))
        ):
            raise ValueError("데이터 급감, 갱신 중단")
        db.execute(
            "CREATE TEMP TABLE staged (LIKE venues INCLUDING DEFAULTS) ON COMMIT DROP"
        )
        with db.cursor().copy(
            "COPY staged (id,doc,raw,words,priority,lat,lng,concepts) FROM STDIN"
        ) as cp:
            for row in snapshot(groups):
                cp.write_row(row)
        db.execute(
            "UPDATE staged SET point=ST_SetSRID(ST_MakePoint(lng,lat),4326)::geography WHERE lat IS NOT NULL"
        )
        db.execute("DELETE FROM venues")
        db.execute("INSERT INTO venues SELECT * FROM staged")
        db.execute(
            """INSERT INTO refresh_state VALUES(true,now(),%s,%s)
            ON CONFLICT(singleton) DO UPDATE SET updated=now(),origin=excluded.origin,counts=excluded.counts""",
            (origin, counts),
        )
        db.execute("ANALYZE venues")


def refresh():
    with httpx.Client(timeout=35) as client:
        install(
            [api_rows(i, client, os.environ["DATA_GO_KR_KEY"]) for i in range(4)], "API"
        )


def init():
    """빈 DB 초기 적재. 공공데이터 API로 받았으면 True 반환."""
    with psycopg.connect() as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
        if db.execute(
            "SELECT 1 FROM venues WHERE concepts IS NOT NULL LIMIT 1"
        ).fetchone():
            return False
    try:
        groups = [csv_rows(i) for i in range(4)]
    except FileNotFoundError:
        if not os.getenv("DATA_GO_KR_KEY"):
            raise RuntimeError("data/ CSV 4종 또는 DATA_GO_KR_KEY 필요") from None
        try:
            refresh()
            return True
        except httpx.HTTPError:
            raise RuntimeError(
                "공공데이터 초기 다운로드 실패. 활용 승인·키·네트워크 확인 필요"
            ) from None
    else:
        install(groups, "CSV")
    return False
