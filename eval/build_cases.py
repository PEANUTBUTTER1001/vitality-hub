"""평가셋 생성기. 질의·조건은 사람이 정의하고, 정답 목록은 검색 코드와 무관한 데이터 필드 SQL로 산출.

실행 중인 Compose db 컨테이너 필요: python -m eval.build_cases
정답이 30건을 넘으면 순위 채점 대신 조건 채점과 결과 존재(nonempty)만 확인.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

K, NM, D, R, W = (
    "(doc->>'k')::int",
    "doc->>'name'",
    "doc->>'district'",
    "doc->>'region'",
    "words",
)


def like(*ts):
    return "(" + " OR ".join(f"words LIKE '%{t}%'" for t in ts) + ")"


FREE = "(doc->>'free')::bool"
SLEEP = "(doc->>'sleep')::bool"


def near(lat, lng, km):
    return f"ST_DWithin(point, ST_SetSRID(ST_MakePoint({lng},{lat}),4326)::geography, {km * 1000})"


def cap(n):
    return f"{K}=1 AND (doc->>'cap')::int>={n}"


def open_at(t, weekend=False):
    a, b = (f"doc->'times'->{int(weekend)}->>{j}" for j in (0, 1))
    return (
        f"({a})<>'' AND ({b})<>'' AND ({a})<>({b}) AND CASE WHEN ({a})<({b}) "
        f"THEN ({a})<='{t}' AND '{t}'<({b}) ELSE ({a})<='{t}' OR '{t}'<({b}) END"
    )


def wk():
    a, b = (f"doc->'times'->1->>{j}" for j in (0, 1))
    return f"({a})<>'' AND ({b})<>'' AND ({a})<>({b})"


def name(n):
    return f"{NM}='{n}'"


def all_(*c):
    return " AND ".join(c)


C = []


def add(cid, cat, query, gold=None, rules=None, filters=None, note=""):
    C.append(
        {
            "case_id": cid,
            "category": cat,
            "query": query,
            "gold": gold,
            "rules": rules or {},
            "filters": filters or {},
            "note": note,
        }
    )


# 1) 정확 명칭
add(
    "EXACT-01",
    "exact_name",
    "새나라어린이공원",
    name("새나라어린이공원"),
    note="공원 명칭 단독",
)
add("EXACT-02", "exact_name", "석봉도서관", name("석봉도서관"), note="개방시설 명칭")
add("EXACT-03", "exact_name", "밀양도래재자연휴양림", name("밀양도래재자연휴양림"))
add("EXACT-04", "exact_name", "용봉산자연휴양림", name("용봉산자연휴양림"))
add(
    "EXACT-05",
    "exact_name",
    "대구학생문화센터 야외공연장",
    name("대구학생문화센터 야외공연장"),
    note="띄어쓰기 포함 명칭",
)
add(
    "EXACT-06",
    "exact_name",
    "용산구 응봉공원",
    all_(name("응봉공원"), f"{D}='용산구'"),
    {"district": "용산구"},
    note="동명 공원 3곳 중 지역 구분",
)
add(
    "EXACT-07",
    "exact_name",
    "독용산성자연휴양림",
    name("독용산성 자연휴양림"),
    note="원본은 띄어쓰기 포함, 붙여 쓴 질의",
)
add("EXACT-08", "exact_name", "효창공원", name("효창공원"))
add("EXACT-09", "exact_name", "청태산휴양림", name("청태산휴양림"))
add(
    "EXACT-10", "exact_name", "광교홍재도서관 세미나실", name("광교홍재도서관 세미나실")
)
add(
    "EXACT-11",
    "exact_name",
    "수원시 기업지원센터 세미나실",
    f"{NM} LIKE '수원시 기업지원센터 세미나실%'",
    note="번호 붙은 동일 시설 2건",
)

# 2) 구어체·의미 질의
add(
    "SEM-01",
    "semantic",
    "서울 용산구에서 가볍게 배드민턴이나 테니스 칠 만한 공원",
    all_(f"{K}=0", f"{D}='용산구'", like("배드민턴", "테니스")),
    {"k": 0, "district": "용산구"},
    note="'이나' 선택 의미",
)
add(
    "SEM-02",
    "semantic",
    "용산구 배드민턴장 있는 공원",
    all_(f"{K}=0", f"{D}='용산구'", like("배드민턴")),
    {"k": 0, "district": "용산구"},
)
add(
    "SEM-03",
    "semantic",
    "대전 동구 허리 돌리기 운동기구",
    all_(f"{K}=3", f"{R}='대전광역시'", f"{D}='동구'", like("트위스트", "허리돌리기")),
    {"k": 3, "region": "대전광역시", "district": "동구"},
    note="띄어 쓴 동의어, 정답 다수라 조건만 채점",
)
add(
    "SEM-04",
    "semantic",
    "강원도 캠핑할 수 있는 휴양림",
    all_(f"{K}=2", f"{R}='강원특별자치도'", like("야영", "캠핑")),
    {"k": 2, "region": "강원특별자치도"},
)
add(
    "SEM-05",
    "semantic",
    "수원에서 세미나 열 곳",
    all_(f"{K}=1", f"{D} LIKE '수원%'", like("세미나")),
    {"k": 1},
    note="'수원'은 시군구 접미사 없음",
)
add(
    "SEM-06",
    "semantic",
    "세종 아이랑 놀 수 있는 놀이터 있는 공원",
    all_(f"{K}=0", f"{R}='세종특별자치시'", like("놀이")),
    {"k": 0, "region": "세종특별자치시"},
    note="정답 다수, 조건만 채점",
)
add(
    "SEM-07",
    "semantic",
    "밀양 목공예 체험 휴양림",
    all_(f"{K}=2", f"{D}='밀양시'", like("목공예")),
    {"k": 2},
)
add(
    "SEM-08",
    "semantic",
    "인천 풋살 할 곳",
    all_(f"{R}='인천광역시'", like("풋살", "축구")),
    {"region": "인천광역시"},
    note="정답 다수, 조건만 채점",
)
add(
    "SEM-09",
    "semantic",
    "부산 걷기 좋은 산책로 있는 공원",
    all_(f"{K}=0", f"{R}='부산광역시'", like("산책", "둘레길", "숲길")),
    {"k": 0, "region": "부산광역시"},
)
add(
    "SEM-10",
    "semantic",
    "대구 달서구 강당 빌릴 곳",
    all_(f"{K}=1", f"{D}='달서구'", like("강당")),
    {"k": 1, "district": "달서구"},
)
add(
    "SEM-11",
    "semantic",
    "광주 광산구 회의실",
    all_(f"{K}=1", f"{D}='광산구'", like("회의")),
    {"k": 1, "district": "광산구"},
    note="원본 시도명이 광주광역시·전남광주통합특별시로 혼재",
)
add(
    "SEM-12",
    "semantic",
    "제주 테니스 칠 곳",
    all_(f"{R}='제주특별자치도'", like("테니스")),
    {"region": "제주특별자치도"},
)

# 3) 복합 조건
add(
    "COND-01",
    "multi_condition",
    "이천에서 10명이 모일 무료 회의실",
    all_(f"{D}='이천시'", FREE, cap(10), like("회의")),
    {"k": 1, "district": "이천시", "free": True, "min_cap": 10},
)
add(
    "COND-02",
    "multi_condition",
    "이천시에서 주말에 50명 이상 무료로 쓸 수 있는 회의실",
    all_(f"{D}='이천시'", FREE, cap(50), like("회의"), wk()),
    {"district": "이천시", "free": True, "min_cap": 50, "weekend_open": True},
)
add(
    "COND-03",
    "multi_condition",
    "대전 동구 주말 오후 3시에 20명 무료 회의실",
    all_(
        f"{R}='대전광역시'",
        f"{D}='동구'",
        FREE,
        cap(20),
        like("회의"),
        open_at("15:00", True),
    ),
    {
        "region": "대전광역시",
        "district": "동구",
        "free": True,
        "min_cap": 20,
        "open_at": {"time": "15:00", "weekend": True},
    },
)
add(
    "COND-04",
    "multi_condition",
    "서울 평일 저녁 7시 100명 강당",
    all_(f"{R}='서울특별시'", cap(100), like("강당"), open_at("19:00")),
    {"region": "서울특별시", "min_cap": 100, "open_at": {"time": "19:00"}},
)
add(
    "COND-05",
    "multi_condition",
    "부산 무료 체육관 30명",
    all_(f"{R}='부산광역시'", FREE, cap(30), like("체육관")),
    {"region": "부산광역시", "free": True, "min_cap": 30},
)
add(
    "COND-06",
    "multi_condition",
    "경기 주말 오전 10시 무료 회의실",
    all_(f"{R}='경기도'", FREE, f"{K}=1", like("회의"), open_at("10:00", True)),
    {
        "region": "경기도",
        "free": True,
        "k": 1,
        "open_at": {"time": "10:00", "weekend": True},
    },
    note="정답 다수, 조건만 채점",
)
add(
    "COND-07",
    "multi_condition",
    "대구 50명 이상 강당",
    all_(f"{R}='대구광역시'", cap(50), like("강당")),
    {"region": "대구광역시", "min_cap": 50},
)
add(
    "COND-08",
    "multi_condition",
    "광주 토요일 오후 2시 무료 회의실",
    all_(f"{R}='광주광역시'", FREE, f"{K}=1", like("회의"), open_at("14:00", True)),
    {
        "region": "광주광역시",
        "free": True,
        "open_at": {"time": "14:00", "weekend": True},
    },
)
add(
    "COND-09",
    "multi_condition",
    "세종 무료 회의실 20명",
    all_(f"{R}='세종특별자치시'", FREE, cap(20), like("회의")),
    {"region": "세종특별자치시", "free": True, "min_cap": 20},
)
add(
    "COND-10",
    "multi_condition",
    "울산 주말 무료 강당",
    all_(f"{R}='울산광역시'", FREE, f"{K}=1", like("강당"), wk()),
    {"region": "울산광역시", "free": True, "weekend_open": True},
)

# 4) 요금 상태 (원본 요금 공란은 미확인 유지)
add(
    "FEE-01",
    "fee_status",
    "호법면 체육공원내 체육관",
    name("호법면 체육공원내 체육관"),
    {"fee": "unknown"},
    note="유료 표기·요금 공란",
)
add(
    "FEE-02",
    "fee_status",
    "서천군생활체육관",
    name("서천군생활체육관"),
    {"fee": "unknown"},
)
add("FEE-03", "fee_status", "춘천 호반체육관", name("호반체육관"), {"fee": "unknown"})
add("FEE-04", "fee_status", "영동체육관", name("영동체육관"), {"fee": "unknown"})
add(
    "FEE-05",
    "fee_status",
    "이천 무료 체육관",
    all_(f"{D}='이천시'", FREE, like("체육관")),
    {"district": "이천시", "free": True},
    note="요금 미확인 시설 혼입 금지",
)
add(
    "FEE-06",
    "fee_status",
    "대구학생문화센터 야외공연장 사용료",
    name("대구학생문화센터 야외공연장"),
    {"fee": "paid"},
    note="질의에 속성어 포함",
)
add(
    "FEE-07",
    "fee_status",
    "독용산성 자연휴양림",
    name("독용산성 자연휴양림"),
    {"fee": "free"},
    note="입장료 무료",
)

# 5) 좌표 결측·반경
DJ = {"lat": 36.3119, "lng": 127.4548}
add(
    "COORD-01",
    "missing_coord",
    "리더스시티 5단지 부출입구",
    name("리더스시티 5단지 부출입구"),
    {"no_coords": True},
    note="좌표 결측, 거리 미표시",
)
add(
    "COORD-02",
    "missing_coord",
    "은어송6단지 606동 뒤",
    name("은어송6단지 606동 뒤"),
    {"no_coords": True},
)
add(
    "COORD-03",
    "missing_coord",
    "트위스트",
    all_(like("트위스트"), near(36.3119, 127.4548, 3)),
    {"within_km": 3, "has_coords": True},
    {**DJ, "radius": 3},
    note="반경 검색에서 좌표 결측 제외",
)
add(
    "COORD-04",
    "missing_coord",
    "공원",
    all_(like("공원"), near(37.5324, 126.9906, 2)),
    {"within_km": 2, "has_coords": True},
    {"lat": 37.5324, "lng": 126.9906, "radius": 2},
)
add(
    "COORD-05",
    "missing_coord",
    "회의실",
    all_(like("회의실"), FREE, near(37.2722, 127.4350, 5)),
    {"within_km": 5, "free": True},
    {"lat": 37.2722, "lng": 127.4350, "radius": 5, "free": True},
)
add(
    "COORD-06",
    "missing_coord",
    "",
    all_(f"{K}=3", near(36.3119, 127.4548, 1)),
    {"within_km": 1, "k": 3},
    {**DJ, "radius": 1, "k": 3},
    note="검색어 없는 반경 탐색",
)

# 6) 숙박
add(
    "LODGE-01",
    "lodging",
    "밀양 숙박 가능한 휴양림",
    all_(f"{K}=2", f"{D}='밀양시'", SLEEP),
    {"k": 2, "sleep": True},
)
add(
    "LODGE-02",
    "lodging",
    "경북 숙박 가능한 휴양림",
    all_(f"{K}=2", f"{R}='경상북도'", SLEEP),
    {"k": 2, "region": "경상북도", "sleep": True},
    note="정답 다수, 조건만 채점",
)
add(
    "LODGE-03",
    "lodging",
    "강원 1박 휴양림",
    all_(f"{K}=2", f"{R}='강원특별자치도'", SLEEP),
    {"k": 2, "region": "강원특별자치도", "sleep": True},
)
add(
    "LODGE-04",
    "lodging",
    "충남에 숙박 되는 자연휴양림",
    all_(f"{K}=2", f"{R}='충청남도'", SLEEP),
    {"k": 2, "region": "충청남도", "sleep": True},
)
add(
    "LODGE-05",
    "lodging",
    "무료 숙박 휴양림",
    None,
    {"empty": True},
    note="무료 숙박을 입증하는 필드 없음",
)

# 7) 후보 없음
add("EMPTY-01", "no_candidate", "제주도 실내 스키장 무료 개방", None, {"empty": True})
add(
    "EMPTY-02",
    "no_candidate",
    "서울 자연휴양림",
    None,
    {"empty": True},
    note="서울 소재 휴양림 0건",
)
add("EMPTY-03", "no_candidate", "세종 휴양림", None, {"empty": True})
add("EMPTY-04", "no_candidate", "대전 스키장", None, {"empty": True})
add("EMPTY-05", "no_candidate", "울릉 아이스링크", None, {"empty": True})

# 8) 화면 필터 조합
add(
    "FILTER-01",
    "ui_filter",
    "배드민턴",
    all_(f"{K}=0", f"{R} IN ('서울특별시','부산광역시')", like("배드민턴")),
    {"k": 0, "regions": ["서울특별시", "부산광역시"]},
    {"k": 0, "regions": ["서울특별시", "부산광역시"]},
)
add(
    "FILTER-02",
    "ui_filter",
    "회의실",
    all_(FREE, cap(30), like("회의실")),
    {"k": 1, "free": True, "min_cap": 30},
    {"k": 1, "free": True, "cap": 30},
)
add(
    "FILTER-03",
    "ui_filter",
    "",
    all_(f"{K}=2", SLEEP, f"{R}='경상남도'"),
    {"k": 2, "sleep": True, "region": "경상남도"},
    {"k": 2, "sleep": True, "regions": ["경상남도"]},
)
add(
    "FILTER-04",
    "ui_filter",
    "강당",
    all_(f"{R}='경기도'", like("강당"), open_at("10:00", True)),
    {"region": "경기도", "open_at": {"time": "10:00", "weekend": True}},
    {"weekend": True, "time": "10:00", "regions": ["경기도"]},
)
add(
    "FILTER-05",
    "ui_filter",
    "트위스트",
    all_(f"{K}=3", f"{R}='대전광역시'", f"{D}='동구'", like("트위스트")),
    {"k": 3, "region": "대전광역시", "district": "동구"},
    {"k": 3, "district": "동구", "regions": ["대전광역시"]},
)
add(
    "FILTER-06",
    "ui_filter",
    "무료 회의실",
    all_(FREE, like("회의실"), f"{R} IN ('대전광역시','세종특별자치시','충청남도')"),
    {"free": True, "regions": ["대전광역시", "세종특별자치시", "충청남도"]},
    {"regions": ["대전광역시", "세종특별자치시", "충청남도"]},
    note="질의 조건과 복수 지역 필터 병합",
)


def q(sql):
    out = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "vitality",
            "-d",
            "vitality",
            "-At",
            "-F",
            "\t",
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT.parent,
        check=True,
    ).stdout
    return [line.split("\t") for line in out.splitlines() if line]


def main():
    lines = []
    for c in C:
        case = {k: c[k] for k in ("case_id", "category", "query")}
        if c["filters"]:
            case["filters"] = c["filters"]
        if c["gold"]:
            rows = q(
                f"SELECT DISTINCT {NM}, {D}, {K} FROM venues WHERE {c['gold']} ORDER BY 1, 2 LIMIT 31"
            )
            print(c["case_id"], len(rows), file=sys.stderr)
            if not rows:
                print("  -> 정답 0건, 조건만 채점", file=sys.stderr)
            elif len(rows) <= 30:
                case["expected"] = [
                    {"name": n, "district": d, "k": int(k)} for n, d, k in rows
                ]
            else:
                print("  -> 정답 30건 초과, 조건만 채점", file=sys.stderr)
                c["rules"]["nonempty"] = True
        if c["rules"]:
            case["must_satisfy"] = c["rules"]
        if c["note"]:
            case["note"] = c["note"]
        lines.append(json.dumps(case, ensure_ascii=False))
    (ROOT / "eval_cases.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    print(len(lines), "cases", file=sys.stderr)


if __name__ == "__main__":
    main()
