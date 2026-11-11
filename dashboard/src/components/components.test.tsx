import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { aCriticalFight, anAlert, someCounts } from "../test/builders";
import { AlertCard } from "./AlertCard";
import { AlertTable } from "./AlertTable";
import { Filters } from "./Filters";
import { SummaryBar } from "./SummaryBar";

describe("AlertTable", () => {
  it("shows one row per alert with its severity, event, score and cameras", () => {
    render(
      <AlertTable
        alerts={[aCriticalFight({ cameras: ["cam-02", "cam-03"] }), anAlert()]}
        onSelect={vi.fn()}
      />,
    );

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText("Critique")).toBeInTheDocument();
    expect(within(rows[0]).getByText("Violence")).toBeInTheDocument();
    expect(within(rows[0]).getByText("70")).toBeInTheDocument();
    expect(within(rows[0]).getByText("cam-03")).toBeInTheDocument();
    expect(within(rows[0]).getByText(/Gestes violents/)).toBeInTheDocument();
  });

  it("highlights the alerts that just arrived", () => {
    const fresh = anAlert();
    render(
      <AlertTable
        alerts={[fresh, anAlert()]}
        freshIds={new Set([fresh.event_id])}
        onSelect={vi.fn()}
      />,
    );

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows[0]).toHaveClass("fresh");
    expect(rows[1]).not.toHaveClass("fresh");
  });

  it("says when there is nothing to show", () => {
    render(<AlertTable alerts={[]} onSelect={vi.fn()} />);

    expect(screen.getByText("Aucune alerte pour ces filtres.")).toBeInTheDocument();
  });

  it("selects an alert on click and with the keyboard", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const first = anAlert();
    const second = anAlert({ cameras: ["cam-03"] });
    render(<AlertTable alerts={[first, second]} selectedId={first.event_id} onSelect={onSelect} />);

    await user.click(screen.getByText("cam-03"));
    screen.getAllByRole("row")[1].focus();
    await user.keyboard("{Enter}");

    expect(onSelect).toHaveBeenNthCalledWith(1, second);
    expect(onSelect).toHaveBeenNthCalledWith(2, first);
    expect(screen.getAllByRole("row")[1]).toHaveAttribute("aria-selected", "true");
  });
});

describe("AlertCard", () => {
  it("explains the alert: keyframe, severity, reasons, cameras and delay", () => {
    const alert = aCriticalFight({
      cameras: ["cam-01", "cam-02"],
      zone: "zone-a",
      track_ids: [3, 4],
    });

    render(<AlertCard alert={alert} apiBase="/api" />);

    expect(screen.getByRole("img")).toHaveAttribute(
      "src",
      `/api/alerts/${alert.event_id}/keyframes/0`,
    );
    expect(screen.getByRole("heading", { name: "Violence" })).toBeInTheDocument();
    expect(screen.getByText("70/100")).toBeInTheDocument();
    expect(screen.getByText(/Sirène locale/)).toBeInTheDocument();
    expect(screen.getByText("Gestes violents entre personnes")).toBeInTheDocument();
    expect(screen.getByText("bonus")).toBeInTheDocument();
    expect(screen.getByText("parking-nord / zone-a")).toBeInTheDocument();
    expect(screen.getByText("#3, #4")).toBeInTheDocument();
    expect(screen.getByText(/\+1\.0 s/)).toBeInTheDocument();
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "70");
  });

  it("switches between keyframes", async () => {
    const user = userEvent.setup();
    const alert = anAlert({ keyframe_urls: ["/alerts/a/keyframes/0", "/alerts/a/keyframes/1"] });
    render(<AlertCard alert={alert} apiBase="/api" />);

    await user.click(screen.getByRole("button", { name: "2" }));

    expect(screen.getByRole("img")).toHaveAttribute("src", "/api/alerts/a/keyframes/1");
  });

  it("says when an alert was replayed after a network cut", () => {
    render(
      <AlertCard
        alert={anAlert({ detected_at: "2026-11-20T22:00:00Z", received_at: "2026-11-20T22:06:00Z" })}
      />,
    );

    expect(screen.getByText("rejouée après une coupure réseau")).toBeInTheDocument();
  });
});

describe("SummaryBar", () => {
  it("shows the counts and filters on a severity when clicked", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<SummaryBar counts={someCounts({ critical: 3, suspect: 5, info: 1 })} onPick={onPick} />);

    expect(screen.getByRole("button", { name: /9\s*Toutes les alertes/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /3\s*Critiques/ }));

    expect(onPick).toHaveBeenCalledWith("critical");
  });

  it("clears the severity filter when the active counter is clicked again", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<SummaryBar counts={someCounts()} activeSeverity="suspect" onPick={onPick} />);

    await user.click(screen.getByRole("button", { name: /Suspectes/ }));

    expect(onPick).toHaveBeenCalledWith("");
  });
});

describe("Filters", () => {
  it("sends the filled-in filters, dates converted to UTC", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Filters onApply={onApply} />);

    await user.selectOptions(screen.getByLabelText("Type"), "violence");
    await user.selectOptions(screen.getByLabelText("Gravité"), "critical");
    await user.type(screen.getByLabelText("Caméra"), " cam-02 ");
    await user.type(screen.getByLabelText("Score min."), "60");
    await user.type(screen.getByLabelText("Du"), "2026-11-01T13:00");
    await user.click(screen.getByRole("button", { name: "Filtrer" }));

    expect(onApply).toHaveBeenCalledWith({
      camera_id: "cam-02",
      event_type: "violence",
      severity: "critical",
      zone: undefined,
      min_score: 60,
      from: new Date("2026-11-01T13:00").toISOString(),
      to: undefined,
    });
  });

  it("clears every field on reset", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Filters onApply={onApply} />);
    await user.type(screen.getByLabelText("Caméra"), "cam-01");

    await user.click(screen.getByRole("button", { name: "Réinitialiser" }));

    expect(screen.getByLabelText("Caméra")).toHaveValue("");
    expect(onApply).toHaveBeenCalledWith({});
  });
});
