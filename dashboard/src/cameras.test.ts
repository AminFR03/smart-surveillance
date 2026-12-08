import { afterEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_FEEDS, checkHealth, isLocalOnly, parseFeeds, streamUrl } from "./cameras";

describe("parseFeeds", () => {
  it("uses the three local cameras when nothing is configured", () => {
    expect(parseFeeds(undefined)).toEqual(DEFAULT_FEEDS);
    expect(parseFeeds("  ")).toEqual(DEFAULT_FEEDS);
    expect(DEFAULT_FEEDS.map((f) => f.base)).toEqual([
      "http://localhost:8101",
      "http://localhost:8102",
      "http://localhost:8103",
    ]);
  });

  it("reads id=address pairs and drops broken entries", () => {
    expect(parseFeeds("cam-01=http://10.0.0.5:8101/ , bad, cam-02=http://10.0.0.6:8102")).toEqual([
      { id: "cam-01", base: "http://10.0.0.5:8101" },
      { id: "cam-02", base: "http://10.0.0.6:8102" },
    ]);
  });
});

describe("streamUrl", () => {
  it("points to the MJPEG stream", () => {
    expect(streamUrl({ id: "cam-01", base: "http://localhost:8101" })).toBe(
      "http://localhost:8101/stream.mjpg",
    );
  });
});

describe("checkHealth", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("is online once the camera has sent a frame", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ frames: 12, fps: 4.8 }))),
    );

    expect(await checkHealth(DEFAULT_FEEDS[0])).toEqual({ online: true, fps: 4.8 });
  });

  it("is offline before the first frame, or when the camera does not answer", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ frames: 0 }))));
    expect((await checkHealth(DEFAULT_FEEDS[0])).online).toBe(false);

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    expect(await checkHealth(DEFAULT_FEEDS[0])).toEqual({ online: false, fps: 0 });
  });
});

describe("isLocalOnly", () => {
  const local = { id: "cam-01", base: "http://localhost:8101" };

  it("is true when a phone opens the cloud dashboard", () => {
    expect(isLocalOnly(local, "dashboard.9.205.251.23.sslip.io")).toBe(true);
  });

  it("is false on the parking PC itself", () => {
    expect(isLocalOnly(local, "localhost")).toBe(false);
  });

  it("is false for a camera on a LAN address", () => {
    expect(isLocalOnly({ id: "cam-02", base: "http://192.168.1.20:8102" }, "example.org")).toBe(false);
  });
});
