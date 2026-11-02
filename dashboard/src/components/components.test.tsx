import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { anAlert } from "../test/builders";
import { AlertCard } from "./AlertCard";
import { AlertTable } from "./AlertTable";
import { Filters } from "./Filters";

describe("AlertTable", () => {
  it("shows one row per alert with its type and confidence", () => {
    render(
      <AlertTable
        alerts={[anAlert({ label: "car", confidence: 0.5 }), anAlert()]}
        onSelect={vi.fn()}
      />,
    );

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText("Voiture")).toBeInTheDocument();
    expect(within(rows[0]).getByText("50 %")).toBeInTheDocument();
  });

  it("says when there is nothing to show", () => {
    render(<AlertTable alerts={[]} onSelect={vi.fn()} />);

    expect(screen.getByText("Aucune alerte pour ces filtres.")).toBeInTheDocument();
  });

  it("selects an alert on click and with the keyboard", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const first = anAlert();
    const second = anAlert({ camera_id: "cam-02" });
    render(<AlertTable alerts={[first, second]} selectedId={first.event_id} onSelect={onSelect} />);

    await user.click(screen.getByText("cam-02"));
    screen.getAllByRole("row")[1].focus();
    await user.keyboard("{Enter}");

    expect(onSelect).toHaveBeenNthCalledWith(1, second);
    expect(onSelect).toHaveBeenNthCalledWith(2, first);
    expect(screen.getAllByRole("row")[1]).toHaveAttribute("aria-selected", "true");
  });
});

describe("AlertCard", () => {
  it("shows the photo and where the alert comes from", () => {
    const alert = anAlert({ site: "entree", camera_id: "cam-07", fog_node: "fog-2" });

    render(<AlertCard alert={alert} apiBase="/api" />);

    expect(screen.getByRole("img")).toHaveAttribute("src", `/api/alerts/${alert.event_id}/photo`);
    expect(screen.getByText("entree / cam-07")).toBeInTheDocument();
    expect(screen.getByText("fog-2")).toBeInTheDocument();
    expect(screen.getByText(/\+1\.0 s/)).toBeInTheDocument();
  });
});

describe("Filters", () => {
  it("sends the filled-in filters, dates converted to UTC", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Filters onApply={onApply} />);

    await user.type(screen.getByLabelText("Site"), " parking-nord ");
    await user.selectOptions(screen.getByLabelText("Type"), "truck");
    await user.type(screen.getByLabelText("Du"), "2026-11-01T13:00");
    await user.click(screen.getByRole("button", { name: "Filtrer" }));

    expect(onApply).toHaveBeenCalledWith({
      site: "parking-nord",
      camera_id: undefined,
      label: "truck",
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
