import { describe, expect, it, vi } from "vitest";
import { aPage, anAlert } from "../test/builders";
import {
  ApiError,
  buildAlertsUrl,
  createAlertsLoader,
  createCountsLoader,
  keyframeUrl,
  type LoadAlerts,
} from "./client";

describe("buildAlertsUrl", () => {
  it("adds only the filters that are set, plus pagination", () => {
    const url = buildAlertsUrl(
      {
        camera_id: "",
        event_type: "violence",
        severity: "critical",
        min_score: 60,
        from: "2026-11-01T00:00:00.000Z",
      },
      { limit: 20, offset: 40 },
      "/api",
    );

    expect(url).toBe(
      "/api/alerts?event_type=violence&severity=critical&min_score=60" +
        "&from=2026-11-01T00%3A00%3A00.000Z&limit=20&offset=40",
    );
  });

  it("keeps a minimum score of zero", () => {
    expect(buildAlertsUrl({ min_score: 0 }, { limit: 10, offset: 0 }, "")).toBe(
      "/alerts?min_score=0&limit=10&offset=0",
    );
  });

  it("works without any filter", () => {
    expect(buildAlertsUrl({}, { limit: 10, offset: 0 }, "")).toBe("/alerts?limit=10&offset=0");
  });
});

describe("keyframeUrl", () => {
  it("prefixes the relative keyframe path with the API base", () => {
    const alert = anAlert({ keyframe_urls: ["/alerts/x/keyframes/0", "/alerts/x/keyframes/1"] });

    expect(keyframeUrl(alert, 1, "/api")).toBe("/api/alerts/x/keyframes/1");
  });
});

describe("createAlertsLoader", () => {
  it("returns the page sent by the API", async () => {
    const page = aPage([anAlert()]);
    const fetchFn = vi.fn().mockResolvedValue(new Response(JSON.stringify(page), { status: 200 }));

    const result = await createAlertsLoader(fetchFn, "/api")({}, { limit: 20, offset: 0 });

    expect(result).toEqual(page);
    expect(fetchFn).toHaveBeenCalledWith("/api/alerts?limit=20&offset=0", expect.any(Object));
  });

  it("raises an ApiError carrying the API detail message", async () => {
    const fetchFn = vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ detail: "from must not be after to" }), { status: 422 }),
      );

    const promise = createAlertsLoader(fetchFn, "/api")({}, { limit: 20, offset: 0 });

    await expect(promise).rejects.toEqual(new ApiError(422, "from must not be after to"));
  });

  it("falls back to the HTTP status when the body is not JSON", async () => {
    const fetchFn = vi.fn().mockResolvedValue(new Response("<html>", { status: 502 }));

    const promise = createAlertsLoader(fetchFn, "/api")({}, { limit: 20, offset: 0 });

    await expect(promise).rejects.toMatchObject({ status: 502, message: "HTTP 502" });
  });
});

describe("createCountsLoader", () => {
  it("asks the API for the total of each severity with a one-item page", async () => {
    const totals = { critical: 3, suspect: 5, info: 1 };
    const loadAlerts = vi
      .fn<LoadAlerts>()
      .mockImplementation(async (filters) =>
        aPage([], { total: totals[filters.severity as keyof typeof totals] }),
      );

    const counts = await createCountsLoader(loadAlerts)();

    expect(counts).toEqual(totals);
    expect(loadAlerts).toHaveBeenCalledWith({ severity: "critical" }, { limit: 1, offset: 0 });
  });
});
