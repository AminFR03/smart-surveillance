import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { LoadAlerts } from "../api/client";
import { aPage, anAlert } from "../test/builders";
import { AlertsPage } from "./AlertsPage";

describe("AlertsPage", () => {
  it("lists alerts and shows the most recent one in detail", async () => {
    const newest = anAlert({ camera_id: "cam-09" });
    const loadAlerts = vi.fn<LoadAlerts>().mockResolvedValue(aPage([newest, anAlert()]));

    render(<AlertsPage loadAlerts={loadAlerts} refreshMs={0} apiBase="/api" />);

    expect(await screen.findByText("2 alertes")).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAttribute("src", `/api${newest.photo_url}`);
  });

  it("reloads from the first page with the chosen filters", async () => {
    const user = userEvent.setup();
    const loadAlerts = vi.fn<LoadAlerts>().mockResolvedValue(aPage([anAlert()]));
    render(<AlertsPage loadAlerts={loadAlerts} refreshMs={0} />);
    await screen.findByText("1 alerte");

    await user.selectOptions(screen.getByLabelText("Type"), "car");
    await user.click(screen.getByRole("button", { name: "Filtrer" }));

    await waitFor(() =>
      expect(loadAlerts).toHaveBeenLastCalledWith(expect.objectContaining({ label: "car" }), {
        limit: 20,
        offset: 0,
      }),
    );
  });

  it("pages forward and back", async () => {
    const user = userEvent.setup();
    const loadAlerts = vi
      .fn<LoadAlerts>()
      .mockImplementation(async (_filters, page) =>
        aPage([anAlert()], { total: 3, limit: page.limit, offset: page.offset }),
      );
    render(<AlertsPage loadAlerts={loadAlerts} refreshMs={0} pageSize={2} />);
    await screen.findByText("1–2");

    await user.click(screen.getByRole("button", { name: /Suivant/ }));
    expect(await screen.findByText("3–3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Suivant/ })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: /Précédent/ }));
    expect(await screen.findByText("1–2")).toBeInTheDocument();
  });

  it("shows an error when the API cannot be reached", async () => {
    const loadAlerts = vi.fn<LoadAlerts>().mockRejectedValue(new Error("network down"));

    render(<AlertsPage loadAlerts={loadAlerts} refreshMs={0} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("network down");
  });

  it("refreshes on its own so new alerts appear without reloading the page", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const loadAlerts = vi
        .fn<LoadAlerts>()
        .mockResolvedValueOnce(aPage([]))
        .mockResolvedValue(aPage([anAlert()]));
      render(<AlertsPage loadAlerts={loadAlerts} refreshMs={1000} />);
      await screen.findByText("Aucune alerte pour ces filtres.");

      await vi.advanceTimersByTimeAsync(1000);

      expect(await screen.findByText("1 alerte")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
