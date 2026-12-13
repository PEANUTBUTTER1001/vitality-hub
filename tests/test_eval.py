import json

import httpx
import pytest

from eval.run_eval import ROOT, evaluate, is_open, load_cases, markdown

ROOM = {
    "name": "중회의실",
    "district": "이천시",
    "k": 1,
    "region": "경기도",
    "free": True,
    "cost": "",
    "cap": 100,
    "sleep": False,
    "addr": "경기도 이천시 테스트로 1",
    "times": [["09:00", "18:00"], ["", ""]],
    "lat": 37.2,
    "distance": None,
}


def case(**kw):
    return {"case_id": "T", "category": "c", "query": "q", **kw}


def test_cases_file_is_valid():
    cases = load_cases(ROOT / "eval_cases.jsonl")
    assert len(cases) >= 50
    assert len({c["category"] for c in cases}) >= 6


def test_rank_metrics():
    paid = {**ROOM, "name": "강당", "free": False, "cost": "30000"}
    report = evaluate(
        [case(expected=[{"name": "중회의실"}])],
        lambda c: {"items": [paid, paid, ROOM], "total": 3},
    )
    s = report["summary"]
    assert (s["hit_at_1"], s["hit_at_3"], s["mrr"]) == (0.0, 1.0, 0.3333)
    assert s["passed"] == 1


def test_rule_violations():
    unknown = {**ROOM, "free": False, "cost": ""}
    rules = {"free": True, "min_cap": 120, "weekend_open": True}
    report = evaluate(
        [case(must_satisfy=rules)], lambda c: {"items": [unknown], "total": 1}
    )
    row = report["cases"][0]
    assert {v.split(":")[0] for v in row["violations"]} == set(rules)
    assert report["summary"]["rule_violation_rate"] == 1.0


def test_match_rules_and_empty():
    cases = [
        case(
            case_id="A",
            expected=[{"name": "중회의실"}],
            must_satisfy={"fee": "unknown"},
        ),
        case(case_id="B", must_satisfy={"empty": True}),
        case(case_id="C", must_satisfy={"no_coords": True}),
        case(case_id="D", must_satisfy={"nonempty": True}),
    ]
    report = evaluate(
        cases, lambda c: {"items": [] if c["case_id"] == "D" else [ROOM], "total": 1}
    )
    a, b, c, d = report["cases"]
    assert a["violations"] == ["fee:free"]
    assert b["violations"] == ["empty:1건 반환"]
    assert c["misses"] == ["match:검증 대상 미반환"] and not c["violations"]
    assert d["misses"] == ["nonempty:결과 없음"] and not d["passed"]
    assert report["summary"]["missing_cases"] == 2


def test_errors_are_failures():
    def broken(c):
        raise httpx.ConnectError("down")

    report = evaluate([case(expected=[{"name": "중회의실"}])], broken)
    assert report["summary"]["errors"] == 1 and report["summary"]["hit_at_3"] == 0.0
    assert "실패 사례 (1건)" in markdown({"meta": {k: "-" for k in META}, **report})


META = ["label", "run_at", "commit", "cases_sha256", "provider", "data"]


def test_open_hours_wrap_midnight():
    assert is_open(["22:00", "06:00"], "23:30") and is_open(["22:00", "06:00"], "05:00")
    assert not is_open(["09:00", "18:00"], "18:00") and not is_open(["", ""], "10:00")


def test_invalid_cases(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(case(must_satisfy={"price": 1})), encoding="utf-8")
    with pytest.raises(ValueError):
        load_cases(path)
