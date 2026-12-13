from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path

import psycopg

from vitality_hub.etl.normalizers import (
    normalize_coordinates,
    normalize_forest_fee,
    normalize_public_open_fee,
    parse_hhmm,
    parse_plus_tokens,
)
from vitality_hub.etl.park_linker import build_park_index, link_equipment_to_park


def stable_row_id(prefix: str, *parts: str) -> str:
    """
    관리번호가 없는 CSV(개방시설·운동기구·휴양림)에서도 재실행 시 항상 같은 ID를 만드는 결정론적 해시 키.
    -> 2번 실행해도 중복 행이 생기지 않는 멱등성(Idempotency) 보장!
    """
    joined = "|".join((p or "").strip() for p in parts)
    digest = hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}:{digest}"


def split_region_from_address(road: str, jibun: str) -> tuple[str | None, str | None]:
    """시도/시군구 컬럼이 없는 CSV(공원·개방시설)에서 주소 앞 2토큰으로 지역 추출"""
    addr = (road or jibun or "").strip()
    tokens = addr.split()
    sido = tokens[0] if len(tokens) >= 1 else None
    sigungu = tokens[1] if len(tokens) >= 2 else None
    return sido, sigungu


def read_cp949_csv(path: Path) -> list[dict[str, str]]:
    """
    공공데이터포털 표준 CSV는 CP949(EUC-KR 확장) 인코딩이 기본.
    일부 UTF-8-SIG 파일이 섞여 들어와도 자동 폴백하도록 안전 처리.
    """
    try:
        with path.open("r", encoding="cp949", newline="") as f:
            return list(csv.DictReader(f))
    except UnicodeDecodeError:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))


def parse_parks(path: Path) -> list[dict]:
    records = []
    for row in read_cp949_csv(path):
        road, jibun = row.get("소재지도로명주소", ""), row.get("소재지지번주소", "")
        sido, sigungu = split_region_from_address(road, jibun)
        coord = normalize_coordinates(row.get("위도"), row.get("경도"))
        amenities = []
        for col in [
            "공원보유시설(운동시설)",
            "공원보유시설(유희시설)",
            "공원보유시설(편익시설)",
            "공원보유시설(교양시설)",
            "공원보유시설(기타시설)",
        ]:
            amenities.extend(parse_plus_tokens(row.get(col)))
        name = (row.get("공원명") or "").strip()
        mgmt_no = (row.get("관리번호") or "").strip()
        place_id = (
            f"park:{mgmt_no}" if mgmt_no else stable_row_id("park", name, road, jibun)
        )
        records.append(
            {
                "id": place_id,
                "source_type": "PARK",
                "intent_tags": ["EXERCISE"],
                "name": name,
                "category": (row.get("공원구분") or "").strip() or None,
                "sido": sido,
                "sigungu": sigungu,
                "road_address": road or None,
                "jibun_address": jibun or None,
                "fee_status": "FREE",
                "fee_amount": 0,
                "fee_raw_text": "무료",
                "capacity": None,
                "weekday_open": None,
                "weekday_close": None,
                "weekend_open": None,
                "weekend_close": None,
                "lodging_avail": False,
                "amenities": list(dict.fromkeys(amenities)),
                "linked_park_id": None,
                "lat": coord[0] if coord else None,
                "lng": coord[1] if coord else None,
                "search_text": f"{name} {sido or ''} {sigungu or ''} {road} {' '.join(amenities)}".strip(),
                "provider_name": (
                    row.get("관리기관명") or row.get("제공기관명") or ""
                ).strip()
                or None,
                "data_ref_date": (row.get("데이터기준일자") or "").strip() or None,
                "raw_payload": row,
            }
        )
    return records


def parse_equipments(path: Path, park_index: dict) -> list[dict]:
    records = []
    for idx, row in enumerate(read_cp949_csv(path)):
        name = (row.get("설치장소명") or "").strip()
        sido = (row.get("시도명") or "").strip() or None
        sigungu = (row.get("시군구명") or "").strip() or None
        road, jibun = row.get("소재지도로명주소", ""), row.get("소재지지번주소", "")
        coord = normalize_coordinates(row.get("위도"), row.get("경도"))
        amenities = parse_plus_tokens(row.get("운동기구명"))

        draft = {
            "sido": sido,
            "sigungu": sigungu,
            "name": name,
            "lat": coord[0] if coord else None,
            "lng": coord[1] if coord else None,
        }
        linked_park_id, final_lat, final_lng = link_equipment_to_park(draft, park_index)

        records.append(
            {
                "id": stable_row_id(
                    "equip", sido or "", sigungu or "", name, road, jibun, str(idx)
                ),
                "source_type": "EQUIPMENT",
                "intent_tags": ["EXERCISE"],
                "name": name,
                "category": "실외운동기구",
                "sido": sido,
                "sigungu": sigungu,
                "road_address": road or None,
                "jibun_address": jibun or None,
                "fee_status": "FREE",
                "fee_amount": 0,
                "fee_raw_text": "무료",
                "capacity": None,
                "weekday_open": None,
                "weekday_close": None,
                "weekend_open": None,
                "weekend_close": None,
                "lodging_avail": False,
                "amenities": amenities,
                "linked_park_id": linked_park_id,
                "lat": final_lat,
                "lng": final_lng,
                "search_text": f"{name} {sido or ''} {sigungu or ''} {road} {' '.join(amenities)}".strip(),
                "provider_name": (
                    row.get("관리기관명") or row.get("제공기관명") or ""
                ).strip()
                or None,
                "data_ref_date": (row.get("데이터기준일자") or "").strip() or None,
                "raw_payload": row,
            }
        )
    return records


def parse_public_open(path: Path) -> list[dict]:
    records = []
    for idx, row in enumerate(read_cp949_csv(path)):
        name = (row.get("개방시설명") or "").strip()
        cat = (row.get("개방시설유형구분") or "").strip() or None
        road, jibun = row.get("소재지도로명주소", ""), row.get("소재지지번주소", "")
        sido, sigungu = split_region_from_address(road, jibun)
        coord = normalize_coordinates(row.get("위도"), row.get("경도"))
        fee_status, fee_amount = normalize_public_open_fee(
            row.get("유료사용여부"), row.get("사용료")
        )
        amenities = parse_plus_tokens(row.get("부대시설정보"))
        cap_raw = (row.get("수용가능인원수") or "").strip()
        capacity = int(cap_raw) if cap_raw.isdigit() and int(cap_raw) > 0 else None
        # 체육관/운동장은 운동+모임 둘 다 태깅해 교차 검색 적중률 확보
        intents = (
            ["MEETING", "EXERCISE"]
            if (cat and any(k in cat for k in ("체육", "운동", "경기")))
            else ["MEETING"]
        )

        records.append(
            {
                "id": stable_row_id("open", name, road, str(idx)),
                "source_type": "PUBLIC_OPEN",
                "intent_tags": intents,
                "name": name,
                "category": cat,
                "sido": sido,
                "sigungu": sigungu,
                "road_address": road or None,
                "jibun_address": jibun or None,
                "fee_status": fee_status,
                "fee_amount": fee_amount,
                "fee_raw_text": (row.get("사용료") or "").strip() or None,
                "capacity": capacity,
                "weekday_open": parse_hhmm(row.get("평일운영시작시각")),
                "weekday_close": parse_hhmm(row.get("평일운영종료시각")),
                "weekend_open": parse_hhmm(row.get("주말운영시작시각")),
                "weekend_close": parse_hhmm(row.get("주말운영종료시각")),
                "lodging_avail": False,
                "amenities": amenities,
                "linked_park_id": None,
                "lat": coord[0] if coord else None,
                "lng": coord[1] if coord else None,
                "search_text": f"{name} {cat or ''} {sido or ''} {sigungu or ''} {road} {' '.join(amenities)}".strip(),
                "provider_name": (
                    row.get("관리기관명") or row.get("제공기관명") or ""
                ).strip()
                or None,
                "data_ref_date": (row.get("데이터기준일자") or "").strip() or None,
                "raw_payload": row,
            }
        )
    return records


def parse_forests(path: Path) -> list[dict]:
    records = []
    for row in read_cp949_csv(path):
        name = (row.get("휴양림명") or "").strip()
        sido = (row.get("시도명") or "").strip() or None
        road = (row.get("소재지도로명주소") or "").strip()
        _, sigungu = split_region_from_address(road, "")
        coord = normalize_coordinates(row.get("위도"), row.get("경도"))
        fee_status, fee_amount, fee_raw = normalize_forest_fee(row.get("입장료"))
        amenities = parse_plus_tokens(row.get("주요시설명"))
        cap_raw = (row.get("수용인원수") or "").strip()
        capacity = int(cap_raw) if cap_raw.isdigit() and int(cap_raw) > 0 else None
        lodging = (row.get("숙박가능여부") or "").strip().upper() == "Y"

        records.append(
            {
                "id": stable_row_id("forest", name, road),
                "source_type": "FOREST",
                "intent_tags": ["LODGING", "EXERCISE"] if lodging else ["EXERCISE"],
                "name": name,
                "category": (row.get("휴양림구분") or "").strip() or None,
                "sido": sido,
                "sigungu": sigungu,
                "road_address": road or None,
                "jibun_address": None,
                "fee_status": fee_status,
                "fee_amount": fee_amount,
                "fee_raw_text": fee_raw,
                "capacity": capacity,
                "weekday_open": None,
                "weekday_close": None,
                "weekend_open": None,
                "weekend_close": None,
                "lodging_avail": lodging,
                "amenities": amenities,
                "linked_park_id": None,
                "lat": coord[0] if coord else None,
                "lng": coord[1] if coord else None,
                "search_text": f"{name} {sido or ''} {sigungu or ''} {road} {' '.join(amenities)}".strip(),
                "provider_name": (
                    row.get("관리기관명") or row.get("제공기관명") or ""
                ).strip()
                or None,
                "data_ref_date": (row.get("데이터기준일자") or "").strip() or None,
                "raw_payload": row,
            }
        )
    return records


UPSERT_SQL = """
INSERT INTO places (
    id, source_type, intent_tags, name, category, sido, sigungu,
    road_address, jibun_address, fee_status, fee_amount, fee_raw_text,
    capacity, weekday_open, weekday_close, weekend_open, weekend_close,
    lodging_avail, amenities, linked_park_id, geom, search_text,
    provider_name, data_ref_date, raw_payload
) VALUES (
    %(id)s, %(source_type)s, %(intent_tags)s, %(name)s, %(category)s, %(sido)s, %(sigungu)s,
    %(road_address)s, %(jibun_address)s, %(fee_status)s, %(fee_amount)s, %(fee_raw_text)s,
    %(capacity)s, %(weekday_open)s, %(weekday_close)s, %(weekend_open)s, %(weekend_close)s,
    %(lodging_avail)s, %(amenities)s, %(linked_park_id)s,
    CASE WHEN %(lat)s IS NOT NULL AND %(lng)s IS NOT NULL
         THEN ST_SetSRID(ST_MakePoint(%(lng)s, %(lat)s), 4326)::geography
         ELSE NULL END,
    %(search_text)s, %(provider_name)s, %(data_ref_date)s, %(raw_payload)s::jsonb
)
ON CONFLICT (id) DO UPDATE SET
    intent_tags = EXCLUDED.intent_tags,
    fee_status = EXCLUDED.fee_status,
    fee_amount = EXCLUDED.fee_amount,
    amenities = EXCLUDED.amenities,
    linked_park_id = EXCLUDED.linked_park_id,
    geom = EXCLUDED.geom,
    search_text = EXCLUDED.search_text,
    raw_payload = EXCLUDED.raw_payload;
"""


def upsert_all(db_url: str, data_dir: Path) -> int:
    # 1) 외래키(linked_park_id) 무결성을 위해 반드시 '도시공원'을 먼저 파싱·적재!
    parks = parse_parks(data_dir / "전국도시공원정보표준데이터.csv")
    park_index = build_park_index(parks)
    equips = parse_equipments(
        data_dir / "전국실외운동기구설치정보표준데이터.csv", park_index
    )
    opens = parse_public_open(data_dir / "전국공공시설개방정보표준데이터.csv")
    forests = parse_forests(data_dir / "전국휴양림표준데이터.csv")

    all_rows = parks + equips + opens + forests
    for r in all_rows:
        r["raw_payload"] = json.dumps(r["raw_payload"], ensure_ascii=False)

    # 2) schema.sql 자동 적용(CREATE TABLE IF NOT EXISTS) + 단일 트랜잭션 고속 배치 Upsert
    schema_path = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
    with psycopg.connect(db_url) as conn:
        if schema_path.exists():
            conn.execute(schema_path.read_text(encoding="utf-8"))
        with conn.cursor() as cur:
            cur.executemany(UPSERT_SQL, all_rows)
        conn.commit()
    return len(all_rows)


if __name__ == "__main__":
    total = upsert_all(
        db_url=os.environ["DATABASE_URL"],
        data_dir=Path(os.getenv("DATA_DIR", "./data")),
    )
    print(f"[ETL 완료] 총 {total:,}건 멱등 Upsert 완료")
