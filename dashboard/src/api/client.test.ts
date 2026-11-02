import { describe, expect, it, vi } from "vitest";
import { aPage, anAlert } from "../test/builders";
import { ApiError, buildAlertsUrl, createAlertsLoader, photoUrl } from "./client";

describe("buildAlertsUrl", () => {
  it("adds only the filters that are set, plus pagination", () => {
    const url = buildAlertsUrl(
      { site: "parking-nord", camera_id: "", label: "car", from: "2026-11-01T00:00:00.000Z" },
      { limit: 20, offset: 40 },
      "/api",
    );

    expect(url).toBe(
      "/api/alerts?site=parking-nord&label=car&from=2026-11-01T00%3A00%3A00.000Z&limit=20&offset=40",
    );
  });

  it("works without any filter", () => {
    expect(buildAlertsUrl({}, { limit: 10, offset: 0 }, "")).toBe("/alerts?limit=10&offset=0");
  });
});

describe("photoUrl", () => {
  it("prefixes the relative photo path with the API base", () => {
    const alert = anAlert();

    expect(photoUrl(alert, "/api")).toBe(`/api/alerts/${alert.event_id}/photo`);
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
