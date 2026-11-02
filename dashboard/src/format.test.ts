import { describe, expect, it } from "vitest";
import { formatConfidence, formatDelay, localInputToUtc } from "./format";

describe("formatConfidence", () => {
  it("shows a rounded percentage", () => {
    expect(formatConfidence(0.874)).toBe("87 %");
  });
});

describe("formatDelay", () => {
  it.each([
    ["2026-11-01T12:00:00Z", "2026-11-01T12:00:01.5Z", "1.5 s"],
    ["2026-11-01T12:00:00Z", "2026-11-01T12:10:30Z", "10 min 30 s"],
    ["2026-11-01T12:00:00Z", "2026-11-01T14:05:00Z", "2 h 5 min"],
    ["2026-11-01T12:00:05Z", "2026-11-01T12:00:00Z", "0.0 s"],
  ])("from %s to %s is %s", (detected, received, expected) => {
    expect(formatDelay(detected, received)).toBe(expected);
  });
});

describe("localInputToUtc", () => {
  it("converts a datetime-local value to an ISO UTC string", () => {
    const value = "2026-11-01T13:00";

    expect(localInputToUtc(value)).toBe(new Date(value).toISOString());
  });

  it.each(["", "not a date"])("returns undefined for %j", (value) => {
    expect(localInputToUtc(value)).toBeUndefined();
  });
});
