"""Synthetic CI-only fixtures. Never overwrite a local dataset."""

import csv
from pathlib import Path

from service.catalog import HEADERS, SOURCES


def seed(path):
    path.mkdir(exist_ok=False)
    for k, row in enumerate(
        [
            {
                "공원명": "응봉공원",
                "공원보유시설(운동시설)": "배드민턴장",
                "위도": "37.54",
                "경도": "127",
                "소재지도로명주소": "서울특별시 용산구 테스트로 1",
            },
            {
                "개방시설명": "창전동행정복지센터 중회의실",
                "유료사용여부": "N",
                "수용가능인원수": "100",
                "주말운영시작시각": "09:00",
                "주말운영종료시각": "18:00",
                "소재지도로명주소": "경기도 이천시 테스트로 2",
            },
            {
                "휴양림명": "테스트휴양림",
                "소재지도로명주소": "경기도 가평군 테스트로 3",
                "입장료": "무료",
                "숙박가능여부": "Y",
            },
            {
                "설치장소명": "체력공원",
                "운동기구명": "트위스트",
                "소재지도로명주소": "대전광역시 동구 테스트로 4",
            },
        ]
    ):
        with (path / f"전국{SOURCES[k][0]}표준데이터.csv").open(
            "x", encoding="utf-8-sig", newline=""
        ) as f:
            writer = csv.DictWriter(f, fieldnames=HEADERS[k].split())
            writer.writeheader()
            writer.writerow(row)


if __name__ == "__main__":
    seed(Path("data"))
