"""고정 평가셋으로 /api/search를 채점하는 하네스.

정답 순위(Hit@1·Hit@3·MRR), 결정론적 조건 위반, 응답 지연(p50·p95)을 같은 기준으로 기록.
실행: python -m eval.run_eval --provider 일반 --label keyword
"""

import argparse
import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import median, quantiles

import httpx

ROOT = Path(__file__).resolve().parent
LABELS = {"일반": "keyword", "Gemini": "gemini", "OpenAI": "openai", "Claude": "claude"}
ITEM_RULES = {
    "k",
    "region",
    "regions",
    "district",
    "free",
    "sleep",
    "min_cap",
    "open_at",
    "weekend_open",
    "within_km",
    "has_coords",
}
MATCH_RULES = {"fee", "no_coords"}
RULES = ITEM_RULES | MATCH_RULES | {"empty", "nonempty"}
TOP = 3


def load_cases(path):
    cases, seen = [], set()
    for no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        case = json.loads(line)
        missing = {"case_id", "category", "query"} - case.keys()
        unknown = set(case.get("must_satisfy", {})) - RULES
        if missing or unknown or case["case_id"] in seen:
            raise ValueError(
                f"{path}:{no} 형식 오류 {missing or unknown or case['case_id']}"
            )
        if any(not e.get("name") for e in case.get("expected", [])):
            raise ValueError(f"{path}:{no} expected 항목에 name 필요")
        if not case.get("expected") and not case.get("must_satisfy"):
            raise ValueError(f"{path}:{no} expected 또는 must_satisfy 필요")
        seen.add(case["case_id"])
        cases.append(case)
    return cases


def fee_status(item):
    return "free" if item.get("free") else "paid" if item.get("cost") else "unknown"


def operating(times):
    start, end = times
    return bool(start and end and start != end)


def is_open(times, at):
    start, end = times
    if not operating(times):
        return False
    return start <= at < end if start < end else at >= start or at < end


def matches(item, expect):
    return all(item.get(key) == value for key, value in expect.items())


def item_violations(item, rules):
    found = []
    checks = {
        "k": lambda v: item.get("k") == v,
        "region": lambda v: item.get("region") == v,
        "regions": lambda v: item.get("region") in v,
        "district": lambda v: (
            item.get("district") == v or v in item.get("addr", "").split()
        ),
        "free": lambda v: not v or item.get("free") is True,
        "sleep": lambda v: not v or item.get("sleep") is True,
        "min_cap": lambda v: item.get("k") == 1 and item.get("cap", 0) >= v,
        "open_at": lambda v: is_open(
            item["times"][int(v.get("weekend", False))], v["time"]
        ),
        "weekend_open": lambda v: not v or operating(item["times"][1]),
        "within_km": lambda v: (
            item.get("distance") is not None and item["distance"] <= v * 1000
        ),
        "has_coords": lambda v: not v or item.get("distance") is not None,
    }
    for key in ITEM_RULES & rules.keys():
        if not checks[key](rules[key]):
            found.append(f"{key}:{item.get('name')}")
    return found


def score(case, resp):
    items = resp.get("items", [])
    rules = case.get("must_satisfy", {})
    expected = case.get("expected", [])
    rank = next(
        (
            i
            for i, item in enumerate(items, 1)
            if any(matches(item, e) for e in expected)
        ),
        None,
    )
    violations = [v for item in items for v in item_violations(item, rules)]
    if rules.get("empty") and (items or resp.get("total")):
        violations.append(f"empty:{resp.get('total')}건 반환")
    misses = ["nonempty:결과 없음"] if rules.get("nonempty") and not items else []
    hit = items[rank - 1] if rank else None
    if hit and "fee" in rules and fee_status(hit) != rules["fee"]:
        violations.append(f"fee:{fee_status(hit)}")
    if (
        hit
        and rules.get("no_coords")
        and (hit.get("lat") is not None or hit.get("distance") is not None)
    ):
        violations.append("no_coords:좌표 또는 거리 표시")
    if not hit and MATCH_RULES & rules.keys():
        misses.append("match:검증 대상 미반환")
    return {
        "rank": rank,
        "hit1": rank == 1 if expected else None,
        "hit3": bool(rank and rank <= TOP) if expected else None,
        "rr": 1 / rank if rank else 0.0 if expected else None,
        "violations": violations,
        "misses": misses,
        "fallback": bool(resp.get("fallback")),
        "total": resp.get("total", 0),
        "top": [item.get("name") for item in items[:TOP]],
    }


def p95(values):
    return (
        quantiles(values, n=20, method="inclusive")[-1]
        if len(values) > 1
        else values[0]
    )


def summarize(rows):
    ranked = [r for r in rows if r.get("hit3") is not None]
    ruled = [r for r in rows if r["rules"]]
    times = [r["ms"] for r in rows if not r.get("error")]

    def ratio(part, whole):
        return round(part / whole, 4) if whole else None

    return {
        "cases": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "pass_rate": ratio(sum(r["passed"] for r in rows), len(rows)),
        "ranked_cases": len(ranked),
        "hit_at_1": ratio(sum(r["hit1"] for r in ranked), len(ranked)),
        "hit_at_3": ratio(sum(r["hit3"] for r in ranked), len(ranked)),
        "mrr": ratio(sum(r["rr"] for r in ranked), len(ranked)),
        "rule_cases": len(ruled),
        "rule_violation_rate": ratio(
            sum(bool(r["violations"]) for r in ruled), len(ruled)
        ),
        "missing_cases": sum(bool(r["misses"]) or r.get("hit3") is False for r in rows),
        "fallback_rate": ratio(sum(r.get("fallback", False) for r in rows), len(rows)),
        "errors": sum(bool(r.get("error")) for r in rows),
        "p50_ms": round(median(times), 1) if times else None,
        "p95_ms": round(p95(times), 1) if times else None,
    }


def evaluate(cases, predictor):
    rows = []
    for case in cases:
        start = time.perf_counter()
        try:
            resp, error = predictor(case), None
        except (httpx.HTTPError, ValueError) as exc:
            resp, error = {}, f"{type(exc).__name__}: {exc}"
        row = {
            "case_id": case["case_id"],
            "category": case["category"],
            "query": case["query"],
            "rules": bool(set(case.get("must_satisfy", {})) - {"nonempty"}),
            "ms": round((time.perf_counter() - start) * 1000, 1),
            **score(case, resp),
        }
        if error:
            row["error"] = error
        row["passed"] = not (
            error or row["hit3"] is False or row["violations"] or row["misses"]
        )
        rows.append(row)
    categories = {}
    for row in rows:
        categories.setdefault(row["category"], []).append(row)
    return {
        "summary": summarize(rows),
        "categories": {k: summarize(v) for k, v in categories.items()},
        "cases": rows,
    }


def markdown(report):
    meta, s = report["meta"], report["summary"]

    def pct(v):
        return "-" if v is None else f"{v * 100:.1f}%"

    lines = [
        f"# 검색 평가 리포트: {meta['label']}",
        "",
        f"- 실행: {meta['run_at']} · 커밋 `{meta['commit']}` · 평가셋 `{meta['cases_sha256']}` · 제공사 {meta['provider']}",
        f"- 데이터: {meta['data']}",
        "",
        "| 지표 | 값 |",
        "|---|---|",
        f"| 통과 | {s['passed']}/{s['cases']} ({pct(s['pass_rate'])}) |",
        f"| Hit@1 · Hit@3 · MRR (정답 지정 {s['ranked_cases']}건) | {pct(s['hit_at_1'])} · {pct(s['hit_at_3'])} · {s['mrr']} |",
        f"| 조건 위반율: 조건에 맞지 않는 결과 반환 (조건 지정 {s['rule_cases']}건) | {pct(s['rule_violation_rate'])} |",
        f"| 누락: 정답 3위 밖·필수 결과 미반환 | {s['missing_cases']}건 |",
        f"| AI 폴백율 · 오류 | {pct(s['fallback_rate'])} · {s['errors']}건 |",
        f"| 지연 p50 · p95 | {s['p50_ms']} ms · {s['p95_ms']} ms |",
        "",
        "| 유형 | 건수 | 통과율 | Hit@3 | MRR | 조건 위반율 |",
        "|---|---|---|---|---|---|",
    ]
    for name, c in report["categories"].items():
        lines.append(
            f"| {name} | {c['cases']} | {pct(c['pass_rate'])} | {pct(c['hit_at_3'])} | "
            f"{'-' if c['mrr'] is None else c['mrr']} | {pct(c['rule_violation_rate'])} |"
        )
    failed = [r for r in report["cases"] if not r["passed"]]
    lines += [
        "",
        f"## 실패 사례 ({len(failed)}건)",
        "",
        "| ID | 질의 | 순위 | 위반·누락·오류 | 상위 결과 |",
        "|---|---|---|---|---|",
    ]
    for r in failed:
        found = r["violations"][:3] + r["misses"]
        reason = r.get("error") or ", ".join(found) or "정답 3위 밖"
        top = ", ".join(r["top"]) or "결과 없음"
        lines.append(
            f"| {r['case_id']} | {r['query']} | {r['rank'] or '-'} | {reason} | {top} |"
        )
    return "\n".join(lines) + "\n"


def commit():
    try:
        return subprocess.run(
            ["git", "describe", "--always", "--dirty"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv=None):
    parser = argparse.ArgumentParser(description="활력통 검색 자동 평가")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--provider", choices=list(LABELS), default="일반")
    parser.add_argument("--label", help="리포트 파일 이름. 기본값은 제공사별 이름")
    parser.add_argument("--cases", default=str(ROOT / "eval_cases.jsonl"))
    parser.add_argument("--out-dir", default=str(ROOT / "reports"))
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args(argv)
    cases = load_cases(args.cases)
    label = args.label or LABELS[args.provider]

    with httpx.Client(base_url=args.api_url, timeout=args.timeout) as client:
        status = client.get("/api/status").raise_for_status().json()

        def predictor(case):
            body = {
                "q": case["query"],
                "provider": args.provider,
                **case.get("filters", {}),
            }
            return client.post("/api/search", json=body).raise_for_status().json()

        predictor({"query": "", "filters": {}})  # 연결 준비 요청은 지연 집계 제외
        report = evaluate(cases, predictor)

    report["meta"] = {
        "label": label,
        "provider": args.provider,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": commit(),
        "cases_sha256": hashlib.sha256(Path(args.cases).read_bytes()).hexdigest()[:12],
        "data": f"{status.get('origin')} {status.get('updated')} · 검색 항목 {status.get('total')}건",
    }
    report = {"meta": report.pop("meta"), **report}
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{label}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out / f"{label}.md").write_text(markdown(report), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"리포트: {out / label}.json, .md")


if __name__ == "__main__":
    main()
