from __future__ import annotations

import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParkRef:
    place_id: str
    sido: str
    sigungu: str
    norm_name: str
    lat: float | None
    lng: float | None


def normalize_place_name(raw: str | None) -> str:
    """
    '응봉공원 야외운동기구', '독서당 공원 내 체육시설' 같은 변형 표기에서
    핵심 공원명('응봉공원', '독서당공원')을 추출해 매칭률을 높인다.
    """
    text = (raw or "").strip()
    # 괄호 부가설명 제거: '호봉산(가좌배수지-정상) 야외운동기구' -> '호봉산 야외운동기구'
    text = re.sub(r"\([^)]*\)", "", text)
    # 운동기구 설치 위치 꼬리표 제거
    text = re.sub(
        r"(야외운동기구|실외운동기구|운동기구|체육시설|내|옆|앞|뒤)$", "", text
    ).strip()
    # 모든 공백 제거 후 소문자 통일
    return re.sub(r"\s+", "", text).lower()


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """두 위경도 좌표 사이의 직선 거리(m) 계산 (동명이공원 오매칭 방어용)"""
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def build_park_index(
    park_records: list[dict],
) -> dict[tuple[str, str, str], list[ParkRef]]:
    """(시도, 시군구, 정규화명) 복합 키 인덱스 생성 -> O(1) 조회"""
    index: dict[tuple[str, str, str], list[ParkRef]] = {}
    for p in park_records:
        key = (
            p.get("sido") or "",
            p.get("sigungu") or "",
            normalize_place_name(p.get("name")),
        )
        if not key[2]:
            continue
        ref = ParkRef(
            place_id=p["id"],
            sido=key[0],
            sigungu=key[1],
            norm_name=key[2],
            lat=p.get("lat"),
            lng=p.get("lng"),
        )
        index.setdefault(key, []).append(ref)
    return index


def link_equipment_to_park(
    equip_record: dict,
    park_index: dict[tuple[str, str, str], list[ParkRef]],
    max_distance_m: float = 500.0,
) -> tuple[str | None, float | None, float | None]:
    """
    실외운동기구 1건에 대해 매칭되는 도시공원 ID와 (필요 시) 보강 좌표를 반환한다.
    반환: (linked_park_id, lat, lng)
    - 매칭 실패 시 원본 좌표(누락이면 None)를 그대로 보존해 억지 연결을 막는다.
    """
    key = (
        equip_record.get("sido") or "",
        equip_record.get("sigungu") or "",
        normalize_place_name(equip_record.get("name")),
    )
    candidates = park_index.get(key)
    eq_lat, eq_lng = equip_record.get("lat"), equip_record.get("lng")

    if not candidates:
        return None, eq_lat, eq_lng

    # 1) 운동기구 자체 좌표가 있으면 500m 이내 가장 가까운 공원만 연결 (동명이공원 방어)
    if eq_lat is not None and eq_lng is not None:
        best_park, best_dist = None, float("inf")
        for cand in candidates:
            if cand.lat is None or cand.lng is None:
                continue
            dist = haversine_meters(eq_lat, eq_lng, cand.lat, cand.lng)
            if dist <= max_distance_m and dist < best_dist:
                best_park, best_dist = cand, dist
        return (best_park.place_id if best_park else None), eq_lat, eq_lng

    # 2) 운동기구 좌표가 누락된 경우, 해당 시군구에 정확히 1개의 공원만 유일 일치할 때만 안전 연결
    if len(candidates) == 1:
        only = candidates[0]
        return only.place_id, only.lat, only.lng

    # 동명 후보가 2개 이상이면 오매칭 위험 -> 연결하지 않고 좌표 NULL 유지!
    return None, None, None
