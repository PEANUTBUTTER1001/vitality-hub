from __future__ import annotations

import re
from datetime import time
from typing import Literal

FeeStatus = Literal["FREE", "PAID", "UNKNOWN"]

KOREA_LAT_RANGE = (33.0, 38.9)
KOREA_LNG_RANGE = (124.5, 132.0)


def parse_plus_tokens(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    seen: set[str] = set()
    result: list[str] = []
    # '+', ',', '/' 구분자를 통합 분리하고 끝의 ' 등' 꼬리표 정리
    for token in re.split(r"[+,/]", raw):
        cleaned = re.sub(r"\s+등$", "", token.strip())
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def normalize_public_open_fee(
    paid_flag: str | None,
    raw_fee: str | None,
) -> tuple[FeeStatus, int | None]:
    flag = (paid_flag or "").strip().upper()
    if flag == "N":
        return "FREE", 0

    digits = re.sub(r"[^0-9]", "", (raw_fee or "").strip())
    amount = int(digits) if digits else 0

    if flag == "Y":
        if amount > 0:
            return "PAID", amount
        return "UNKNOWN", None  # 절대 0원(무료)으로 오안내하지 않음

    return "UNKNOWN", None


def normalize_forest_fee(
    raw_fee: str | None,
) -> tuple[FeeStatus, int | None, str | None]:
    text = (raw_fee or "").strip()
    if not text:
        return "UNKNOWN", None, None
    if text in {"무료", "N", "0", "없음"}:
        return "FREE", 0, text
    match = re.search(r"([0-9,]+)\s*원", text)
    if match:
        return "PAID", int(match.group(1).replace(",", "")), text
    return "UNKNOWN", None, text


def normalize_coordinates(
    raw_lat: str | None,
    raw_lng: str | None,
) -> tuple[float, float] | None:
    try:
        lat = float((raw_lat or "").strip())
        lng = float((raw_lng or "").strip())
    except ValueError:
        return None
    if not (KOREA_LAT_RANGE[0] <= lat <= KOREA_LAT_RANGE[1]):
        return None
    if not (KOREA_LNG_RANGE[0] <= lng <= KOREA_LNG_RANGE[1]):
        return None
    return lat, lng


def parse_hhmm(raw: str | None) -> time | None:
    text = (raw or "").strip()
    if text == "24:00":
        return time(23, 59)
    match = re.match(r"^(\d{1,2}):(\d{2})$", text)
    if not match:
        return None
    h, m = int(match.group(1)), int(match.group(2))
    if 0 <= h <= 23 and 0 <= m <= 59:
        return time(h, m)
    return None
