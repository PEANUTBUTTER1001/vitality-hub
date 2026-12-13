CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS places (
    id              TEXT PRIMARY KEY,
    source_type     TEXT NOT NULL CHECK (
                        source_type IN ('PARK','EQUIPMENT','PUBLIC_OPEN','FOREST')
                    ),
    intent_tags     TEXT[] NOT NULL DEFAULT '{}',
    name            TEXT NOT NULL,                 -- 시설명/공원명/설치장소명/휴양림명
    category        TEXT,                          -- 세부 유형 (근린공원, 강당, 회의실, 공유림 등)
    sido            TEXT,                          -- 정규화 시도명 (예: "대전광역시")
    sigungu         TEXT,                          -- 정규화 시군구명 (예: "동구")
    road_address    TEXT,
    jibun_address   TEXT,

    -- 핵심 경계 규칙: 무료/유료/요금미확인 3상태를 명시적으로 구분!
    fee_status      TEXT NOT NULL CHECK (fee_status IN ('FREE', 'PAID', 'UNKNOWN')),
    fee_amount      INTEGER,                       -- 확정 숫자 요금 (UNKNOWN일 때는 NULL)
    fee_raw_text    TEXT,                          -- 휴양림 등 복합 요금 원문 보존

    capacity        INTEGER,                       -- 수용가능인원수 (모임/숙박 필터용)
    weekday_open    TIME,                          -- 평일 운영 시작
    weekday_close   TIME,                          -- 평일 운영 종료
    weekend_open    TIME,                          -- 주말 운영 시작
    weekend_close   TIME,                          -- 주말 운영 종료
    lodging_avail   BOOLEAN DEFAULT FALSE,         -- 숙박 가능 여부 (휴양림)

    -- '+'로 묶여 있던 운동기구·보유시설·주요시설을 중복 제거 배열로 저장
    amenities       TEXT[] NOT NULL DEFAULT '{}',
    -- 공원↔실외운동기구 연결 외래키(매칭된 경우만 설정)
    linked_park_id  TEXT REFERENCES places(id) ON DELETE SET NULL,

    -- PostGIS 지리 좌표 (WGS84 경위도). 좌표 누락 시 NULL 유지 -> 거리 미산출!
    geom            GEOGRAPHY(Point, 4326),

    -- Phase 2 키워드 검색용 통합 텍스트 (시설명 + 주소 + 보유시설)
    search_text     TEXT NOT NULL,
    -- Phase 4 벡터 검색용 임베딩 (예: 1536차원 또는 bge-m3 1024차원)
    embedding       VECTOR(1536),

    provider_name   TEXT,                          -- 출처 제공기관명
    data_ref_date   DATE,                          -- 데이터 기준일자
    raw_payload     JSONB NOT NULL DEFAULT '{}'    -- 원본 행 전체 보존 (데이터 손실 0)

    CONSTRAINT places_unknown_fee_amount_null
        CHECK (fee_status <> 'UNKNOWN' OR fee_amount IS NULL)
);

-- 1) 한국어 부분일치·유사어 키워드 검색용 pg_trgm GIN 인덱스
CREATE INDEX IF NOT EXISTS idx_places_search_trgm
    ON places USING GIN (search_text gin_trgm_ops);

-- 2) PostGIS 반경·거리 계산용 공간 GiST 인덱스
CREATE INDEX IF NOT EXISTS idx_places_geom
    ON places USING GIST (geom);

-- 3) 지역·요금·유형 복합 SQL 필터 인덱스
CREATE INDEX IF NOT EXISTS idx_places_filter
    ON places (sido, sigungu, fee_status, source_type);

-- 4) 배열(의도 태그, 보유시설) 포함 검색용 GIN 인덱스
CREATE INDEX IF NOT EXISTS idx_places_amenities ON places USING GIN (amenities);
CREATE INDEX IF NOT EXISTS idx_places_intents   ON places USING GIN (intent_tags);
