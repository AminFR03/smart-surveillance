import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CheckHealth } from "../cameras";
import { CameraWall } from "./CameraWall";

const feeds = [
  { id: "cam-01", base: "http://localhost:8101" },
  { id: "cam-02", base: "http://localhost:8102" },
  { id: "cam-03", base: "http://localhost:8103" },
];

const onlyCam03Down: CheckHealth = async (feed) =>
  feed.id === "cam-03" ? { online: false, fps: 0 } : { online: true, fps: 4.8 };

describe("CameraWall", () => {
  it("shows the live stream of every online camera", async () => {
    render(<CameraWall feeds={feeds} checkHealth={onlyCam03Down} pollMs={0} />);

    const cam01 = await screen.findByRole("img", { name: "Vidéo en direct de cam-01" });
    expect(cam01).toHaveAttribute("src", "http://localhost:8101/stream.mjpg");
    expect(screen.getByRole("img", { name: "Vidéo en direct de cam-02" })).toBeInTheDocument();
    expect(screen.getAllByText(/En direct · 4\.8 i\/s/)).toHaveLength(2);
  });

  it("says when a camera is offline instead of showing a broken image", async () => {
    render(<CameraWall feeds={feeds} checkHealth={onlyCam03Down} pollMs={0} />);

    const tile = await screen.findByRole("figure", { name: "Caméra cam-03" });
    expect(await within(tile).findByText("Hors ligne")).toBeInTheDocument();
    expect(within(tile).queryByRole("img")).not.toBeInTheDocument();
  });

  it("follows a camera taken over by another PC", async () => {
    const moved = [
      { id: "cam-02", base: "http://192.168.0.175:8102", fallbacks: ["http://192.168.0.12:8102"] },
    ];
    const onlyPc1: CheckHealth = async (feed) =>
      feed.base === "http://192.168.0.12:8102" ? { online: true, fps: 4.8 } : { online: false, fps: 0 };

    render(<CameraWall feeds={moved} checkHealth={onlyPc1} pollMs={0} />);

    const video = await screen.findByRole("img", { name: "Vidéo en direct de cam-02" });
    expect(video).toHaveAttribute("src", "http://192.168.0.12:8102/stream.mjpg");
    expect(screen.getByText("reprise par 192.168.0.12")).toBeInTheDocument();
  });

  it("frames the cameras of the selected alert", async () => {
    render(
      <CameraWall feeds={feeds} highlighted={["cam-02"]} checkHealth={onlyCam03Down} pollMs={0} />,
    );

    const cam02 = await screen.findByRole("figure", { name: "Caméra cam-02" });
    expect(cam02).toHaveClass("highlighted");
    expect(within(cam02).getByText("dans l'alerte")).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: "Caméra cam-01" })).not.toHaveClass("highlighted");
  });

  it("checks the cameras again regularly", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const check = vi.fn<CheckHealth>().mockResolvedValue({ online: false, fps: 0 });
      render(<CameraWall feeds={feeds} checkHealth={check} pollMs={1000} />);
      await vi.advanceTimersByTimeAsync(0);
      const firstRound = check.mock.calls.length;

      await vi.advanceTimersByTimeAsync(1000);

      expect(firstRound).toBe(3);
      expect(check.mock.calls.length).toBe(6);
    } finally {
      vi.useRealTimers();
    }
  });

  it("renders nothing without cameras", () => {
    const { container } = render(<CameraWall feeds={[]} pollMs={0} />);

    expect(container).toBeEmptyDOMElement();
  });
});
