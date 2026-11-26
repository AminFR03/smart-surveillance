import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

describe("App", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("camera-only mode shows the cameras without alerts or counters", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new Error("pas de caméra"));
    vi.stubGlobal("fetch", fetchMock);

    render(<App view="cameras" />);

    expect(screen.getByText("Nœud fog-edge · caméra en direct")).toBeInTheDocument();
    expect(await screen.findByRole("figure", { name: "Caméra cam-01" })).toBeInTheDocument();
    expect(screen.queryByText(/Toutes les alertes/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Critiques/i)).not.toBeInTheDocument();
    // seules les caméras sont interrogées, jamais l'API des alertes
    for (const [url] of fetchMock.mock.calls) {
      expect(String(url)).toMatch(/\/health$/);
    }
  });
});
