import pytest

from vitality_hub.etl.normalizers import (
    normalize_coordinates,
    normalize_forest_fee,
    normalize_public_open_fee,
    parse_plus_tokens,
)


def test_paid_yes_with_blank_fee_becomes_unknown():
    # 실제 CSV 사례: 호법면 체육공원내 체육관 (유료사용여부=Y, 사용료='')
    status, amount = normalize_public_open_fee("Y", "")
    assert status == "UNKNOWN"
    assert amount is None


def test_paid_yes_with_zero_fee_becomes_unknown():
    # 유료인데 0원으로 기재된 경우도 무료 오안내 방지를 위해 UNKNOWN 처리
    status, amount = normalize_public_open_fee("Y", "0")
    assert status == "UNKNOWN"
    assert amount is None


def test_paid_no_becomes_free():
    # 실제 CSV 사례: 창전동행정복지센터 중회의실 (유료사용여부=N)
    status, amount = normalize_public_open_fee("N", "")
    assert status == "FREE"
    assert amount == 0


def test_missing_coordinates_returns_none():
    # 실제 CSV 사례: 은어송6단지 606동 뒤 (실외운동기구 위경도 공란 4,238건 중 1건)
    assert normalize_coordinates("", "") is None
    assert normalize_coordinates("0", "0") is None  # 이상치(0,0) 차단


def test_plus_tokens_deduplicates_preserving_order():
    # 실제 CSV 사례: 리더스시티 5단지 부출입구
    raw = "트위스트+트위스트+노르딕머신+노르딕머신+에어워킹+에어워킹"
    assert parse_plus_tokens(raw) == ["트위스트", "노르딕머신", "에어워킹"]


@pytest.mark.parametrize(
    "raw,expected_status,expected_amount",
    [
        ("무료", "FREE", 0),
        ("N", "FREE", 0),  # 용봉산자연휴양림 실제 사례
        ("일반1000원+단체800원", "PAID", 1000),  # 밀양도래재자연휴양림 실제 사례
    ],
)
def test_forest_fee_variants(raw, expected_status, expected_amount):
    status, amount, _ = normalize_forest_fee(raw)
    assert status == expected_status
    assert amount == expected_amount
