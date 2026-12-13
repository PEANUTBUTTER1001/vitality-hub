import json

import httpx
import pytest
from pydantic import ValidationError

from service.catalog import api_rows, normalize, snapshot
from service.search import PROVIDERS, Request, extract, parse

ADDRESS = {"소재지도로명주소": "부산광역시 동구 테스트로 10"}


@pytest.mark.parametrize(
    "cost",
    [
        "30000원~50000원",
        "1인당 2000원(2시간)",
        "50000",
        "(개인)무료+(전용 사용 시) 사용료 부과",
    ],
)
def test_no_fake_price(cost):
    for flag in ("Y", "N"):
        row = normalize(
            1, {**ADDRESS, "개방시설명": "강당", "사용료": cost, "유료사용여부": flag}
        )
        assert not row["free"] and row["cost"] == cost


def test_identity_and_raw():
    parks = [
        {**ADDRESS, "관리번호": "26170-00001", "공원명": name}
        for name in ["부산진성공원", "중앙공원"]
    ]
    rooms = [{**ADDRESS, "개방시설명": "강당", "사용료": x} for x in ["30000", "50000"]]
    forest = [
        {**ADDRESS, "휴양림명": "자연휴양림", "입장료": "무료", "숙박가능여부": "Y"}
    ]
    equipment = [
        {**ADDRESS, "설치장소명": "중앙공원", "운동기구명": x}
        for x in ["하늘걷기", "트위스트"]
    ]
    groups = [parks, rooms, forest, equipment]
    a = list(snapshot(groups))
    b = list(snapshot([g[::-1] for g in groups]))
    assert {x[0] for x in a} == {x[0] for x in b}
    assert len(a) == 6
    assert sum(len(x[2].obj) for x in a) == 7
    assert len(a[-1][1].obj["items"]) == 2
    assert not a[0][1].obj["free"] and a[0][1].obj["lat"] is None


def test_conditions():
    s = parse("대전 동구 주말 오후 3시에 20명 무료 회의실")
    assert (s.region, s.district, s.time, s.weekend, s.cap, s.free) == (
        "대전광역시",
        "동구",
        "15:00",
        True,
        20,
        True,
    )
    assert s.terms == ["회의실"]
    assert Request(regions=["서울특별시", "경기도"]).regions == ["서울특별시", "경기도"]
    for kw in (
        {"lat": 37},
        {"radius": 2},
        {"time": "24:99"},
        {"cap": -1},
        {"regions": ["서울특별시"] * 19},
    ):
        with pytest.raises(ValidationError):
            Request(**kw)


@pytest.mark.parametrize(
    "index,field",
    [(0, "parkNm"), (1, "openFcltyNm"), (2, "rcrfrstNm"), (3, "instlPlcNm")],
)
def test_pagination(index, field):
    def handler(request):
        n = request.url.params["pageNo"]
        assert request.url.params["serviceKey"] == "test+key"
        item = {field: "시설" + n, "rdnmadr": "주소", "lctnRoadNmAddr": "주소"}
        return httpx.Response(
            200,
            json={
                "response": {
                    "header": {"resultCode": "00"},
                    "body": {"items": [item], "totalCount": "2"},
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        rows = api_rows(index, client, "test%2Bkey")
    assert [normalize(index, r)["name"] for r in rows] == ["시설1", "시설2"]


def test_repeated_page():
    body = {
        "response": {
            "header": {"resultCode": "00"},
            "body": {"items": [{"parkNm": "공원"}], "totalCount": 3},
        }
    }
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body))
        ) as client,
        pytest.raises(ValueError, match="반복"),
    ):
        api_rows(0, client, "fake")


@pytest.mark.parametrize("name", PROVIDERS)
def test_providers(name, monkeypatch):
    monkeypatch.setenv(PROVIDERS[name][0] + "_API_KEY", "fake")

    def handler(request):
        data = json.loads(request.content)
        if name == "Gemini":
            assert (
                "/models/" in request.url.path
                and request.headers["x-goog-api-key"] == "fake"
            )
        else:
            assert data["model"]
        raw = json.dumps({"terms": ["회의실"], "cap": 10})
        response = {
            "Gemini": {"candidates": [{"content": {"parts": [{"text": raw}]}}]},
            "OpenAI": {"choices": [{"message": {"content": raw}}]},
            "Claude": {"content": [{"text": raw}]},
        }
        assert (
            request.url.host
            == {
                "Gemini": "generativelanguage.googleapis.com",
                "OpenAI": "api.openai.com",
                "Claude": "api.anthropic.com",
            }[name]
        )
        return httpx.Response(200, json=response[name])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        slots = extract("회의실 10명", name, client)
    assert slots.cap == 10 and slots.terms == ["회의실"]
