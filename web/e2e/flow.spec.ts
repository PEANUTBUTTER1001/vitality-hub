import { test, expect } from "@playwright/test";

test("비회원 탐색, 저장, 외부 지도", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("article").first()).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  const first = page.locator(".title").first();
  const title = await first.innerText();
  await page.locator(".save").first().click();
  await page.reload();
  await page.getByText("저장한 장소", { exact: true }).click();
  await expect(page.locator("article")).toHaveCount(1);
  await expect(first).toHaveText(title);
  await first.click();
  await expect(page.getByText("네이버지도")).toHaveAttribute(
    "href",
    /^https:\/\/map\.naver\.com\//,
  );
  await expect(page.getByText("카카오맵")).toHaveAttribute(
    "href",
    /^https:\/\/map\.kakao\.com\//,
  );
  await page.getByLabel("닫기").click();
  await page.locator(".save").first().click();
  await expect(page.getByText("저장한 장소가 없어요")).toBeVisible();
});

test("목록형·박스형 보기 전환 유지", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("article").first()).toBeVisible();
  await expect(page.locator(".grid")).not.toHaveClass(/list/);
  await page.getByLabel("목록형 보기").click();
  await expect(page.getByLabel("목록형 보기")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(page.locator(".grid")).toHaveClass(/list/);
  await page.reload();
  await expect(page.locator(".grid.list article").first()).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.getByLabel("박스형 보기").click();
  await expect(page.locator(".grid")).not.toHaveClass(/list/);
});

test("검색 방식 라디오 선택", async ({ page }) => {
  // 키 설정 여부와 무관하게 Gemini만 사용 가능한 상태로 고정
  await page.route("**/api/status", async (route) => {
    const res = await route.fetch();
    await route.fulfill({
      response: res,
      json: { ...(await res.json()), providers: ["Gemini"] },
    });
  });
  await page.goto("/");
  const modes = page.getByRole("radiogroup", { name: "검색 방식" });
  await expect(modes.getByRole("radio")).toHaveCount(2);
  await expect(modes.getByRole("radio", { name: "일반" })).toBeChecked();
  await expect(modes.getByRole("radio", { name: "OpenAI" })).toHaveCount(0);
  await expect(page.locator("article").first()).toBeVisible();
  // 검색어 없는 둘러보기는 방식 변경 시 첫 페이지 재조회 없음(무한 스크롤 추가 조회는 제외)
  let searches = 0;
  page.on("request", (r) => {
    if (r.url().includes("/api/search") && r.postDataJSON()?.offset === 0)
      searches++;
  });
  await modes.getByText("Gemini").click();
  await expect(modes.getByRole("radio", { name: "Gemini" })).toBeChecked();
  await modes.getByText("일반").click();
  await modes.getByText("Gemini").click();
  await page.waitForTimeout(300);
  expect(searches).toBe(0);
  await expect(page.getByText("에 전송됩니다")).toHaveCount(0);
  await expect(page.getByLabel("검색 제공사")).toHaveCount(0);
});

test("지역 복수 선택 드롭다운", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("article").first()).toBeVisible();
  await page.locator("header .location").click();
  const panel = page.getByRole("dialog", { name: "상세 필터 옵션" });
  await expect(panel.getByRole("tab", { name: "지역" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await panel.getByLabel("서울특별시").check();
  await panel.getByLabel("대전광역시").check();
  await expect(panel.getByLabel("전국")).not.toBeChecked();
  await panel.getByText("적용하기").click();
  await expect(panel).toBeHidden();
  await expect(page.locator(".notice")).toContainText("서울특별시, 대전광역시");
  await expect(page.locator("header .location")).toContainText("외 1");
  await expect(page.locator("article").first()).toBeVisible();
  for (const addr of await page.locator(".addr").allInnerTexts())
    expect(addr).toMatch(/^(서울특별시|대전광역시)/);
  await page.getByLabel("상세 필터").click();
  await expect(panel).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
});

test("무한 스크롤과 카드 상세", async ({ page, request }) => {
  const status = await (await request.get("/api/status")).json();
  test.skip(status.total <= 24, "추가 페이지가 없는 데이터");
  await page.goto("/");
  await expect(page.locator("article").first()).toBeVisible();
  const before = await page.locator("article").count();
  await page.mouse.wheel(0, 20000);
  await expect
    .poll(() => page.locator("article").count())
    .toBeGreaterThan(before);
  await expect(page.getByText("더 많은 장소 보기")).toHaveCount(0);
  // 카드 이미지 영역(제목 버튼 바깥) 클릭
  await page
    .locator(".card")
    .first()
    .click({ position: { x: 30, y: 30 } });
  await expect(page.locator("dialog[open]")).toBeVisible();
});

test("조건 검색 및 결과 없음 복구", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("article").first()).toBeVisible();
  const query = page.getByLabel("장소 검색");
  await query.fill("이천에서 10명이 모일 무료 회의실");
  await query.press("Enter");
  await expect(
    page.getByText("창전동행정복지센터 중회의실", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("상세 필터").click();
  await page.getByLabel("모임 최소 인원").fill("99999");
  await page.getByText("적용하기").click();
  await expect(page.getByText("조건에 맞는 장소가 없어요")).toBeVisible();
  await page.getByText("전체 장소 보기").click();
  await page.getByText("내 주변").click();
  await expect(page.locator(".eyebrow").first()).toContainText("km");
  await page.getByLabel("상세 필터").click();
  await page.getByLabel("검색 반경").fill("1");
  await page.getByText("적용하기").click();
  await expect(page.locator(".notice")).toContainText("1km");
});

test("API 조건 위반 검사", async ({ request }) => {
  async function search(data: object) {
    const r = await request.post("/api/search", { data });
    expect(r.ok()).toBeTruthy();
    return (await r.json()).items;
  }
  const rooms = await search({ q: "주말 오후 3시에 20명 무료 회의실" });
  expect(rooms.length).toBeGreaterThan(0);
  for (const r of rooms) {
    expect(r.free).toBe(true);
    expect(r.cap).toBeGreaterThanOrEqual(20);
    expect(r.times[1][0] <= "15:00" && r.times[1][1] > "15:00").toBe(true);
  }
  expect(await search({ free: true, sleep: true })).toHaveLength(0);
  const nearby = await search({
    lat: 37.54,
    lng: 127,
    radius: 1,
    order: "거리순",
  });
  expect(nearby.length).toBeGreaterThan(0);
  for (const r of nearby) expect(r.distance).toBeLessThanOrEqual(1000);
  const multi = await search({ regions: ["서울특별시", "대전광역시"] });
  expect(multi.length).toBeGreaterThan(0);
  for (const r of multi)
    expect(["서울특별시", "대전광역시"]).toContain(r.region);
  const region = await search({ q: "대전 동구 트위스트" });
  expect(region.length).toBeGreaterThan(0);
  for (const r of region)
    expect([r.region, r.district]).toEqual(["대전광역시", "동구"]);
});
