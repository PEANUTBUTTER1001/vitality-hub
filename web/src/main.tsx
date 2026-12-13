import { useEffect, useRef, useState, ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  Bookmark,
  MapPin,
  ChevronDown,
  Search,
  LayoutGrid,
  List,
  TreePine,
  Users,
  Mountain,
  Dumbbell,
  SlidersHorizontal,
  X,
  LocateFixed,
} from "lucide-react";
import { scene, illustrations } from "./art";
import "./site.css";

const types = ["공원", "모임 공간", "자연휴양림", "운동기구"];
const typeIcons = [TreePine, Users, Mountain, Dumbbell];
function TypeIcon({ k }: { k: number }) {
  const Icon = typeIcons[k];
  return <Icon size={13} aria-hidden />;
}
const sources = [
  "도시공원정보",
  "공공시설개방정보",
  "휴양림",
  "실외운동기구설치정보",
];
const defaultFilters = {
  regions: [] as string[],
  district: "",
  cap: 0,
  time: "",
  weekend: false,
  free: false,
  sleep: false,
  radius: 0,
};
type Filters = typeof defaultFilters;
type Place = {
  id: string;
  k: number;
  name: string;
  kind: string;
  region: string;
  addr: string;
  lat: number | null;
  lng: number | null;
  distance: number | null;
  items: string[];
  duration: string;
  cost: string;
  free: boolean;
  sleep: boolean;
  cap: number;
  closed: string;
  times: string[][];
  org: string;
  tel: string;
  date: string;
};
type Config = {
  regions: string[];
  providers: string[];
  total: number;
  origin: string;
  updated: string;
  auto: boolean;
};
type Result = {
  items: Place[];
  total: number;
  fallback: boolean;
  slots: Omit<Filters, "regions"> & {
    region: string;
    terms: string[];
    k: number;
  };
};
const key = "vitality:saved";
const viewKey = "vitality:view";
const providers = ["일반", "Gemini", "OpenAI", "Claude"];
type View = "grid" | "list";
function savedView(): View {
  try {
    return localStorage.getItem(viewKey) === "list" ? "list" : "grid";
  } catch {
    return "grid";
  }
}
function savedIds(): string[] {
  try {
    const ids = JSON.parse(localStorage.getItem(key) || "[]");
    return Array.isArray(ids) ? ids.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}
function fee(r: Place) {
  if (r.free) return r.k === 2 ? "입장 무료" : "무료";
  if (r.cost) return r.k === 2 ? "입장료 확인" : "요금 확인";
  return r.k === 2 ? "입장료 미확인" : "요금 미확인";
}
function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby="dialogTitle"
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="pad">
        <div className="between">
          <h2 id="dialogTitle">{title}</h2>
          <button className="close" aria-label="닫기" onClick={close}>
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

function Detail({
  r,
  saved,
  toggle,
  close,
}: {
  r: Place;
  saved: boolean;
  toggle: () => void;
  close: () => void;
}) {
  const [copy, setCopy] = useState("주소 복사");
  const address = encodeURIComponent(r.addr);
  const kakao =
    r.lat && r.lng
      ? "https://map.kakao.com/link/map/" +
        encodeURIComponent(r.name) +
        "," +
        r.lat +
        "," +
        r.lng
      : "https://map.kakao.com/link/search/" + address;
  const fields = [
    ["주소", r.addr],
    [
      r.k === 2 ? "입장료" : "이용 요금",
      r.free ? fee(r) : r.cost || "요금 미확인 · 기관 문의",
    ],
    [
      "숙박",
      r.k === 2 ? (r.sleep ? "가능 · 숙박 요금 별도 확인" : "숙박 불가") : "",
    ],
    ["기준 시간", r.duration ? r.duration + "시간" : ""],
    [
      "수용 인원",
      r.cap ? r.cap + "명" + (r.k === 2 ? " (시설 전체 기준)" : "") : "",
    ],
    ...r.times.map(([a, b], j) => [
      j ? "주말" : "평일",
      a && b ? a + " ~ " + b : "",
    ]),
    ["휴관일", r.closed],
    ["보유 시설", r.items.join(" · ")],
    ["관리기관", r.org],
    ["전화", r.tel],
    ["출처", "공공데이터포털 · 전국" + sources[r.k] + " 표준데이터"],
    ["기준일", r.date],
  ];
  return (
    <Modal title={r.name} close={close}>
      <p className="eyebrow">
        {types[r.k]} · {r.kind}
      </p>
      <div className="links">
        <a
          href={"https://map.naver.com/p/search/" + address}
          target="_blank"
          rel="noopener noreferrer"
        >
          네이버지도
        </a>
        <a href={kakao} target="_blank" rel="noopener noreferrer">
          카카오맵
        </a>
      </div>
      <dl>
        {fields
          .filter((x) => x[1])
          .map(([label, value]) => (
            <div style={{ display: "contents" }} key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
      </dl>
      <small>방문 전 휴관일과 이용 조건을 관리기관에 확인해 주세요.</small>
      <div className="actions">
        <button className="light" onClick={toggle}>
          <Bookmark size={17} fill={saved ? "currentColor" : "none"} />
          {saved ? "저장됨" : "장소 저장"}
        </button>
        <button
          className="primary"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(r.addr);
              setCopy("복사 완료");
            } catch {
              setCopy("주소 직접 선택");
            }
          }}
        >
          {copy}
        </button>
      </div>
    </Modal>
  );
}

type Tab = "region" | "cond";
function Filter({
  value,
  apply,
  close,
  regions,
  located,
  tab: initial,
}: {
  value: Filters;
  apply: (v: Filters) => void;
  close: () => void;
  regions: string[];
  located: boolean;
  tab: Tab;
}) {
  const [f, set] = useState(value);
  const [tab, setTab] = useState(initial);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => setTab(initial), [initial]);
  useEffect(() => {
    // 바깥 클릭·Esc로 닫기. 여는 버튼(.filter, .location)은 각자 토글 처리
    const down = (e: MouseEvent) => {
      const t = e.target as Element;
      if (!ref.current?.contains(t) && !t.closest?.(".filter, .location"))
        close();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    document.addEventListener("mousedown", down);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("mousedown", down);
      document.removeEventListener("keydown", key);
    };
  }, [close]);
  const pick = (r: string) =>
    set({
      ...f,
      regions: f.regions.includes(r)
        ? f.regions.filter((x) => x !== r)
        : [...f.regions, r],
    });
  return (
    <div
      className="dropdown"
      ref={ref}
      role="dialog"
      aria-label="상세 필터 옵션"
    >
      <div className="dtabs" role="tablist">
        {(["region", "cond"] as const).map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            className={tab === t ? "on" : ""}
            onClick={() => setTab(t)}
          >
            {t === "region"
              ? "지역" + (f.regions.length ? " " + f.regions.length : "")
              : "이용 조건"}
          </button>
        ))}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          apply(f);
        }}
      >
        {tab === "region" ? (
          <>
            <div className="checks">
              <label className="check">
                <input
                  type="checkbox"
                  checked={!f.regions.length}
                  onChange={() => set({ ...f, regions: [] })}
                />
                전국
              </label>
              {regions.map((r) => (
                <label className="check" key={r}>
                  <input
                    type="checkbox"
                    checked={f.regions.includes(r)}
                    onChange={() => pick(r)}
                  />
                  {r}
                </label>
              ))}
            </div>
            <label className="field">
              시·군·구
              <input
                placeholder="예) 이천시"
                value={f.district}
                onChange={(e) => set({ ...f, district: e.target.value.trim() })}
              />
            </label>
          </>
        ) : (
          <>
            <div className="checks">
              {(["weekend", "free", "sleep"] as const).map((k, j) => (
                <label className="check" key={k}>
                  <input
                    type="checkbox"
                    checked={f[k]}
                    onChange={(e) => set({ ...f, [k]: e.target.checked })}
                  />
                  {
                    [
                      "주말 운영시간",
                      "무료만 (휴양림은 입장료)",
                      "숙박 가능 휴양림",
                    ][j]
                  }
                </label>
              ))}
            </div>
            {f.free && f.sleep && (
              <p>숙박비 무료 여부는 확인할 수 없어 결과에서 제외돼요.</p>
            )}
            <div className="fields">
              <label className="field">
                모임 최소 인원
                <input
                  type="number"
                  min="1"
                  max="100000"
                  placeholder="예) 10"
                  value={f.cap || ""}
                  onChange={(e) => set({ ...f, cap: +e.target.value })}
                />
              </label>
              <label className="field">
                모임 희망 시각
                <input
                  type="time"
                  value={f.time}
                  onChange={(e) => set({ ...f, time: e.target.value })}
                />
              </label>
              {located && (
                <label className="field">
                  검색 반경 (km)
                  <input
                    type="number"
                    min="1"
                    max="100"
                    value={f.radius || ""}
                    placeholder="제한 없음"
                    onChange={(e) => set({ ...f, radius: +e.target.value })}
                  />
                </label>
              )}
            </div>
          </>
        )}
        <div className="actions">
          <button
            className="light"
            type="button"
            onClick={() => set(defaultFilters)}
          >
            초기화
          </button>
          <button className="primary">적용하기</button>
        </div>
      </form>
    </div>
  );
}

function App() {
  const [cfg, setCfg] = useState<Config>();
  const [input, setInput] = useState(""),
    [q, setQ] = useState("");
  const [provider, setProvider] = useState("일반"),
    [order, setOrder] = useState("추천순");
  // 키가 설정된 AI만 노출. 일반은 항상 포함.
  const modes = providers.filter(
    (p) => p === "일반" || cfg?.providers.includes(p),
  );
  const [k, setK] = useState(-1),
    [filters, setFilters] = useState(defaultFilters);
  const [fav, setFav] = useState(savedIds),
    [only, setOnly] = useState(false);
  const [view, setView] = useState<View>(savedView);
  const [pos, setPos] = useState<{ lat: number; lng: number }>();
  const [panel, open] = useState<Tab | "">(""),
    [detail, inspect] = useState<Place>();
  const [busy, loading] = useState(true),
    [error, fail] = useState(false),
    [message, say] = useState("");
  const [result, setResult] = useState<Result>(),
    [page, setPage] = useState(0),
    [reload, retry] = useState(0);
  const sentinel = useRef<HTMLDivElement>(null),
    listKey = useRef("");
  const more = !!result && !error && result.items.length < result.total;
  useEffect(() => {
    const el = sentinel.current;
    if (!el || busy || !more) return;
    // 목록 끝이 화면 아래 600px 안으로 들어오면 다음 12건 요청
    // 목록 조건이 바뀐 뒤(저장 목록·필터 전환) 늦게 도착한 이전 목록 알림 무시
    const key = listKey.current;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting && listKey.current === key) {
          observer.disconnect();
          setPage((n) => n + 1);
        }
      },
      { rootMargin: "0px 0px 600px" },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [busy, more]);
  const top = () =>
    document.querySelector("main")?.scrollIntoView({ behavior: "smooth" });
  const active = Object.values(filters).some((v) =>
    Array.isArray(v) ? v.length : v,
  );
  const favorites = only ? fav.join(",") : "";
  const close = () => {
    open("");
    inspect(undefined);
  };
  function reset(book = false) {
    setInput("");
    setQ("");
    setK(-1);
    setOnly(book);
    setOrder("추천순");
    setFilters(defaultFilters);
    setPage(0);
    say("");
    if (book) top();
    else window.scrollTo(0, 0);
  }
  function toggle(r: Place) {
    const next = fav.includes(r.id)
      ? fav.filter((x) => x !== r.id)
      : [...fav, r.id];
    if (next.length > 1000) {
      say("저장은 1,000곳까지 가능해요.");
      return;
    }
    setFav(next);
    if (only) setPage(0);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      say("브라우저 저장이 차단되어 이 화면에서만 유지돼요.");
    }
  }
  function changeView(next: View) {
    setView(next);
    try {
      localStorage.setItem(viewKey, next);
    } catch {
      // 저장 차단 시 현재 화면에서만 유지
    }
  }
  function submit(text: string) {
    setOnly(false);
    setInput(text);
    setQ(text.trim());
    setK(-1);
    setPage(0);
    retry((x) => x + 1);
    top();
  }
  function location() {
    if (pos) {
      setPos(undefined);
      setPage(0);
      setOrder("추천순");
      setFilters({ ...filters, radius: 0 });
      say("");
      return;
    }
    if (!navigator.geolocation) {
      say("위치를 지원하지 않는 브라우저입니다.");
      return;
    }
    say("현재 위치 확인 중…");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setPos({ lat: coords.latitude, lng: coords.longitude });
        setOrder("거리순");
        setPage(0);
        say("");
      },
      () => say("위치 권한을 확인하거나 상세 필터에서 지역을 선택해 주세요."),
      { timeout: 8000 },
    );
  }
  useEffect(() => {
    if (cfg) return;
    fetch("/api/status")
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((c: Config) => setCfg(c))
      .catch(() => {
        fail(true);
        loading(false);
      });
  }, [reload, cfg]);
  // 검색어 없는 둘러보기는 검색 방식과 무관 → 방식 변경 시 재조회 제외
  const engine = q ? provider : "일반";
  // 첫 페이지부터 다시 불러오는 조건 묶음. 렌더 시점에 갱신해 이전 목록 알림 판별
  listKey.current = JSON.stringify([
    filters,
    k,
    q,
    order,
    engine,
    pos,
    only,
    favorites,
    reload,
  ]);
  useEffect(() => {
    if (!cfg) return;
    const controller = new AbortController();
    loading(true);
    fail(false);
    if (!page) setResult(undefined);
    fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        ...filters,
        k,
        q,
        order,
        provider: engine,
        ...pos,
        radius: filters.radius || null,
        offset: page * 12,
        ids: only ? fav : null,
      }),
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data: Result) => {
        if (!controller.signal.aborted)
          setResult((prev) =>
            page && prev
              ? { ...data, items: [...prev.items, ...data.items] }
              : data,
          );
      })
      .catch(() => {
        if (!controller.signal.aborted) fail(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) loading(false);
      });
    return () => controller.abort();
  }, [cfg, filters, k, q, order, engine, pos, only, favorites, page, reload]);
  const slots = result?.slots;
  const summary = [
    q && "“" + q + "”",
    filters.regions.length ? filters.regions.join(", ") : slots?.region,
    filters.district || slots?.district,
    (filters.free || slots?.free) && "무료",
    (filters.sleep || slots?.sleep) && "숙박 가능",
    filters.cap || slots?.cap ? (filters.cap || slots?.cap) + "명 이상" : "",
    filters.time || slots?.time,
    (filters.weekend || slots?.weekend) && "주말",
    filters.radius ? filters.radius + "km 이내" : "",
  ].filter(Boolean);
  return (
    <>
      <header className="wrap">
        <nav>
          <button className="logo" onClick={() => reset()}>
            <svg viewBox="0 0 40 40">
              <path
                d="M3 13Q11 12 18 24L28 11Q34 5 38 12L24 34Q17 41 12 32Z"
                fill="#07835f"
              />
              <path d="M3 13Q18 11 18 34Q5 31 3 13" fill="#7acc54" />
              <circle cx="19" cy="7" r="5" fill="#ff9849" />
            </svg>
            활력통
          </button>
          <button className={!only ? "on" : ""} onClick={() => reset()}>
            장소 찾기
          </button>
          <button className={only ? "on" : ""} onClick={() => reset(true)}>
            <Bookmark size={17} />
            저장한 장소
          </button>
        </nav>
        <button
          className="location"
          onClick={() => {
            open("region");
            top();
          }}
        >
          <MapPin size={17} />
          <span>
            {filters.regions.length
              ? filters.regions[0] +
                (filters.regions.length > 1
                  ? " 외 " + (filters.regions.length - 1)
                  : "")
              : "전국"}
          </span>
          <ChevronDown size={15} />
        </button>
      </header>
      <section className="hero">
        <img className="scene" src={scene} alt="" fetchPriority="high" />
        <div className="wrap">
          <h1>
            오늘은 어디서
            <br />
            <strong>활력</strong>을 채울까요?
          </h1>
          {modes.length > 1 && (
            <div className="modes" role="radiogroup" aria-label="검색 방식">
              <b>검색 방식</b>
              {modes.map((p) => (
                <label key={p} className={provider === p ? "on" : ""}>
                  <input
                    type="radio"
                    name="provider"
                    value={p}
                    checked={provider === p}
                    onChange={() => {
                      setProvider(p);
                      // 검색어가 있을 때만 새 방식으로 재검색
                      if (q) setPage(0);
                    }}
                  />
                  {p}
                </label>
              ))}
            </div>
          )}
          <form
            className="search"
            onSubmit={(e) => {
              e.preventDefault();
              submit(input);
            }}
          >
            <Search size={22} />
            <input
              type="search"
              aria-label="장소 검색"
              placeholder="예) 이천 무료 회의실"
              value={input}
              maxLength={160}
              onChange={(e) => setInput(e.target.value)}
            />
            <button className="primary">검색</button>
          </form>
          <div className="row quick">
            <b>추천 검색</b>
            {["배드민턴 공원", "무료 회의실", "숙박 가능한 휴양림"].map((t) => (
              <button key={t} onClick={() => submit(t)}>
                {t}
              </button>
            ))}
          </div>
        </div>
      </section>
      <main className="wrap">
        <div className="strip">
          <div className="tabs">
            {[LayoutGrid, ...typeIcons].map((Icon, i) => (
              <button
                key={i}
                className={"pill " + (k === i - 1 ? "on" : "")}
                onClick={() => {
                  setK(i - 1);
                  setPage(0);
                }}
              >
                <Icon size={18} />
                {["전체", ...types][i]}
              </button>
            ))}
          </div>
          <button
            aria-label="상세 필터"
            aria-expanded={!!panel}
            className={"filter " + (active ? "on" : "")}
            onClick={() => open(panel ? "" : "cond")}
          >
            <SlidersHorizontal size={18} />
            <span>상세 필터</span>
          </button>
          {panel && (
            <Filter
              value={filters}
              close={close}
              tab={panel}
              regions={cfg?.regions || []}
              located={!!pos}
              apply={(f) => {
                setFilters(f);
                setPage(0);
                close();
              }}
            />
          )}
        </div>
        <div className="between results">
          <h2>
            {only
              ? "저장한 장소"
              : q || active || k >= 0 || pos || order !== "추천순"
                ? "검색 결과 " +
                  (result ? result.total.toLocaleString() + "곳" : "")
                : "둘러보기"}
          </h2>
          <div className="actions">
            <div className="switch" role="group" aria-label="보기 방식">
              {(
                [
                  ["grid", LayoutGrid, "박스형"],
                  ["list", List, "목록형"],
                ] as const
              ).map(([v, Icon, label]) => (
                <button
                  key={v}
                  className={view === v ? "on" : ""}
                  aria-label={label + " 보기"}
                  aria-pressed={view === v}
                  title={label + " 보기"}
                  onClick={() => changeView(v)}
                >
                  <Icon size={16} />
                  <span>{label}</span>
                </button>
              ))}
            </div>
            <select
              aria-label="정렬"
              value={order}
              onChange={(e) => {
                setPage(0);
                setOrder(e.target.value);
              }}
            >
              {["추천순", "이름순", "기준일순", ...(pos ? ["거리순"] : [])].map(
                (s) => (
                  <option key={s}>{s}</option>
                ),
              )}
            </select>
            <button className="light" onClick={location}>
              <LocateFixed size={17} />
              {pos ? "위치 해제" : "내 주변"}
            </button>
          </div>
        </div>
        {message && <p role="status">{message}</p>}
        {!!summary.length && (
          <div className="notice">
            {summary.join(" · ")}
            <button onClick={() => reset(only)}>초기화</button>
          </div>
        )}
        {result?.fallback && (
          <p role="status">AI 연결이 어려워 일반 검색으로 전환했어요.</p>
        )}
        {(filters.time || slots?.time || filters.weekend || slots?.weekend) && (
          <p>운영시간 기준입니다. 상세정보에서 휴관일을 확인해 주세요.</p>
        )}
        {!!result?.items.length && (
          <div className={view === "list" ? "grid list" : "grid"}>
            {result?.items.map((r, i) => (
              <article key={r.id} className="card">
                <img
                  className="art"
                  src={illustrations[r.k]}
                  alt=""
                  loading={i < 3 ? "eager" : "lazy"}
                />
                <button
                  aria-label={r.name + " 저장"}
                  aria-pressed={fav.includes(r.id)}
                  className={"save " + (fav.includes(r.id) ? "saved" : "")}
                  onClick={() => toggle(r)}
                >
                  <Bookmark
                    size={17}
                    fill={fav.includes(r.id) ? "currentColor" : "none"}
                  />
                </button>
                <div className="info">
                  <div className="between">
                    <span className="eyebrow">
                      <TypeIcon k={r.k} />
                      {types[r.k]}{" "}
                      {r.distance != null
                        ? "· " + (r.distance / 1000).toFixed(1) + "km"
                        : pos
                          ? "· 거리 미확인"
                          : ""}
                    </span>
                    <span className={"tag " + (r.free ? "positive" : "")}>
                      {fee(r)}
                    </span>
                  </div>
                  <h3>
                    <button className="title" onClick={() => inspect(r)}>
                      {r.name}
                    </button>
                  </h3>
                  <div className="addr">
                    <MapPin size={15} />
                    {r.addr}
                  </div>
                  <div className="tags">
                    {[
                      r.k === 1 && r.cap ? r.cap + "명 수용" : "",
                      r.sleep ? "숙박 가능" : "",
                      ...r.items.filter((x) => x.length <= 15),
                    ]
                      .filter(Boolean)
                      .slice(0, 3)
                      .map((t, j) => (
                        <span key={j} className="tag">
                          {t}
                        </span>
                      ))}
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
        {error ? (
          <div className="empty">
            검색 결과를 불러오지 못했어요.{" "}
            <button className="primary" onClick={() => retry((x) => x + 1)}>
              다시 시도
            </button>
          </div>
        ) : busy ? (
          <div className="center" role="status">
            장소를 찾고 있어요…
          </div>
        ) : (
          result &&
          (!result.items.length ? (
            <div className="empty">
              <h3>
                {only && !fav.length
                  ? "저장한 장소가 없어요"
                  : "조건에 맞는 장소가 없어요"}
              </h3>
              <p>
                {(filters.sleep || slots?.sleep) &&
                (filters.free || slots?.free)
                  ? "무료 입장과 무료 숙박은 달라요. 숙박 요금은 별도 확인이 필요해요."
                  : "다른 검색어나 필터를 사용해 보세요."}
              </p>
              <button className="primary" onClick={() => reset()}>
                전체 장소 보기
              </button>
            </div>
          ) : (
            more && <div ref={sentinel} className="sentinel" aria-hidden />
          ))
        )}
      </main>
      {detail && (
        <Detail
          r={detail}
          close={close}
          saved={fav.includes(detail.id)}
          toggle={() => toggle(detail)}
        />
      )}
      <footer className="wrap">
        활력통 · 공공데이터포털 전국 표준데이터 4종{" "}
        {cfg &&
          " · " +
            cfg.total.toLocaleString() +
            "곳 · " +
            new Date(cfg.updated).toLocaleDateString("ko") +
            " 반영 (" +
            cfg.origin +
            ")"}
        <br />
        일러스트는 시설 유형을 나타내며 실제 모습과 다를 수 있습니다. 별도 키를
        설정한 검색 제공사만 선택할 수 있습니다.
      </footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
