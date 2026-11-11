import { describe, expect, it } from "vitest";
import {
  formatAgo,
  formatDelay,
  isBonusReason,
  localInputToUtc,
  reasonName,
  wasReplayed,
} from "./format";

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

describe("formatAgo", () => {
  const now = Date.parse("2026-11-20T22:00:00Z");

  it.each([
    ["2026-11-20T21:59:58Z", "à l'instant"],
    ["2026-11-20T21:59:30Z", "il y a 30 s"],
    ["2026-11-20T21:55:00Z", "il y a 5 min"],
    ["2026-11-20T19:00:00Z", "il y a 3 h"],
    ["2026-11-18T22:00:00Z", "il y a 2 j"],
  ])("%s is %s", (iso, expected) => {
    expect(formatAgo(iso, now)).toBe(expected);
  });
});

describe("wasReplayed", () => {
  it("flags alerts that waited in the outbox during a network cut", () => {
    expect(wasReplayed("2026-11-20T22:00:00Z", "2026-11-20T22:06:00Z")).toBe(true);
    expect(wasReplayed("2026-11-20T22:00:00Z", "2026-11-20T22:00:02Z")).toBe(false);
  });
});

describe("reasons", () => {
  it("translates the hub codes and keeps unknown ones readable", () => {
    expect(reasonName("fight")).toBe("Gestes violents entre personnes");
    expect(reasonName("new_rule")).toBe("new_rule");
  });

  it("knows the bonus reasons", () => {
    expect(isBonusReason("night")).toBe(true);
    expect(isBonusReason("fight")).toBe(false);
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
