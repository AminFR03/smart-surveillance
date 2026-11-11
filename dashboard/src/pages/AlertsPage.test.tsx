import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { LoadAlerts, LoadCounts } from "../api/client";
import { aCriticalFight, aPage, anAlert, someCounts } from "../test/builders";
import { AlertsPage } from "./AlertsPage";

const counts: LoadCounts = async () => someCounts({ critical: 1, suspect: 1 });

describe("AlertsPage", () => {
  it("lists alerts, shows the counters and the most recent alert in detail", async () => {
    const newest = aCriticalFight();
    const loadAlerts = vi.fn<LoadAlerts>().mockResolvedValue(aPage([newest, anAlert()]));

    render(<AlertsPage cameraFeeds={[]} loadAlerts={loadAlerts} loadCounts={counts} refreshMs={0} apiBase="/api" />);

    expect(await screen.findByText("2 alertes")).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAttribute("src", `/api${newest.keyframe_urls[0]}`);
    expect(screen.getByRole("button", { name: /1\s*Critiques/ })).toBeInTheDocument();
    expect(screen.getByText(/En direct/)).toBeInTheDocument();
  });

  it("shows the live cameras and frames those of the selected alert", async () => {
    const fight = aCriticalFight({ cameras: ["cam-01", "cam-03"] });
    const loadAlerts = vi.fn<LoadAlerts>().mockResolvedValue(aPage([fight]));
    const feeds = ["cam-01", "cam-02", "cam-03"].map((id, i) => ({
      id,
      base: `http://localhost:810${i + 1}`,
    }));

    render(
      <AlertsPage
        cameraFeeds={feeds}
        checkCameraHealth={async () => ({ online: true, fps: 5 })}
        loadAlerts={loadAlerts}
        loadCounts={counts}
        refreshMs={0}
      />,
    );

    expect(await screen.findByRole("img", { name: "Vidéo en direct de cam-02" })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("figure", { name: "Caméra cam-01" })).toHaveClass("highlighted"),
    );
    expect(screen.getByRole("figure", { name: "Caméra cam-03" })).toHaveClass("highlighted");
    expect(screen.getByRole("figure", { name: "Caméra cam-02" })).not.toHaveClass("highlighted");
  });

  it("reloads from the first page with the chosen filters", async () => {
    const user = userEvent.setup();
    const loadAlerts = vi.fn<LoadAlerts>().mockResolvedValue(aPage([anAlert()]));
    render(<AlertsPage cameraFeeds={[]} loadAlerts={loadAlerts} loadCounts={counts} refreshMs={0} />);
    await screen.findByText("1 alerte");

    await user.selectOptions(screen.getByLabelText("Type"), "violence");
    await user.click(screen.getByRole("button", { name: "Filtrer" }));

    await waitFor(() =>
      expect(loadAlerts).toHaveBeenLastCalledWith(
        expect.objectContaining({ event_type: "violence" }),
        { limit: 20, offset: 0 },
      ),
    );
  });

  it("filters on a severity from its counter", async () => {
    const user = userEvent.setup();
    const loadAlerts = vi.fn<LoadAlerts>().mockResolvedValue(aPage([anAlert()]));
    render(<AlertsPage cameraFeeds={[]} loadAlerts={loadAlerts} loadCounts={counts} refreshMs={0} />);
    await screen.findByText("1 alerte");

    await user.click(screen.getByRole("button", { name: /Critiques/ }));

    await waitFor(() =>
      expect(loadAlerts).toHaveBeenLastCalledWith(
        expect.objectContaining({ severity: "critical" }),
        { limit: 20, offset: 0 },
      ),
    );
    expect(screen.getByLabelText("Gravité")).toHaveValue("critical");
  });

  it("pages forward and back", async () => {
    const user = userEvent.setup();
    const loadAlerts = vi
      .fn<LoadAlerts>()
      .mockImplementation(async (_filters, page) =>
        aPage([anAlert()], { total: 3, limit: page.limit, offset: page.offset }),
      );
    render(<AlertsPage cameraFeeds={[]} loadAlerts={loadAlerts} loadCounts={counts} refreshMs={0} pageSize={2} />);
    await screen.findByText("1–2");

    await user.click(screen.getByRole("button", { name: /Suivant/ }));
    expect(await screen.findByText("3–3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Suivant/ })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: /Précédent/ }));
    expect(await screen.findByText("1–2")).toBeInTheDocument();
  });

  it("shows an error when the API cannot be reached", async () => {
    const loadAlerts = vi.fn<LoadAlerts>().mockRejectedValue(new Error("network down"));

    render(<AlertsPage cameraFeeds={[]} loadAlerts={loadAlerts} loadCounts={counts} refreshMs={0} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("network down");
    expect(screen.getByText("API injoignable")).toBeInTheDocument();
  });

  it("announces a new critical alert, highlights it and shows it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const old = anAlert();
      const fight = aCriticalFight({ cameras: ["cam-02"] });
      const loadAlerts = vi
        .fn<LoadAlerts>()
        .mockResolvedValueOnce(aPage([old]))
        .mockResolvedValue(aPage([fight, old]));
      render(<AlertsPage cameraFeeds={[]} loadAlerts={loadAlerts} loadCounts={counts} refreshMs={1000} />);
      await screen.findByText("1 alerte");
      expect(screen.queryByText(/Nouvelle alerte critique/)).not.toBeInTheDocument();

      await vi.advanceTimersByTimeAsync(1000);

      expect(await screen.findByText(/Nouvelle alerte critique/)).toBeInTheDocument();
      expect(screen.getAllByRole("row")[1]).toHaveClass("fresh");
      expect(screen.getByRole("heading", { name: "Violence" })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps the alert chosen by the operator when new ones arrive", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      const chosen = anAlert({ event_type: "intrusion", reasons: ["restricted_zone"] });
      const other = anAlert();
      const loadAlerts = vi
        .fn<LoadAlerts>()
        .mockResolvedValueOnce(aPage([other, chosen]))
        .mockResolvedValue(aPage([aCriticalFight(), other, chosen]));
      render(<AlertsPage cameraFeeds={[]} loadAlerts={loadAlerts} loadCounts={counts} refreshMs={1000} />);
      await screen.findByText("2 alertes");

      await user.click(within(screen.getByRole("table")).getByText("Intrusion"));
      await vi.advanceTimersByTimeAsync(1000);
      await screen.findByText("3 alertes");

      expect(screen.getByRole("heading", { name: "Intrusion" })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
