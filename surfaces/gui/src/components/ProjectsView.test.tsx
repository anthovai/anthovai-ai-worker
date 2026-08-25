import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { ProjectsView } from "./ProjectsView";
import type { SessionInfo } from "../types";

const session = (over: Partial<SessionInfo> & { workspace: string }): SessionInfo =>
  ({
    session_id: over.session_id || `s-${Math.random()}`,
    agent: "cowork",
    model: "m",
    mode: "interactive",
    updated_at: "2026-08-25T09:00:00Z",
    messages: 2,
    ...over,
  }) as SessionInfo;

function mount(over: Partial<Parameters<typeof ProjectsView>[0]> = {}) {
  return render(
    <ProjectsView
      projects={over.projects ?? []}
      sessions={over.sessions ?? []}
      activeWorkspace={over.activeWorkspace ?? ""}
      onOpenProject={over.onOpenProject ?? (() => {})}
      onNewProject={over.onNewProject ?? (() => {})}
    />,
  );
}

afterEach(cleanup);

describe("ProjectsView", () => {
  it("explains what a project is when there are none, and offers to start one", () => {
    mount();

    expect(screen.getByTestId("projects-empty").textContent).toContain("No projects yet");
    expect(screen.getAllByText("New project").length).toBeGreaterThan(0);
  });

  it("shows the work inside a project, not just its name", () => {
    mount({
      projects: [{ path: "/w/alpha", name: "Alpha", exists: true }],
      sessions: [
        session({ workspace: "/w/alpha" }),
        session({ workspace: "/w/alpha", attention: 3 }),
        session({ workspace: "/w/other" }),
      ],
    });

    const card = document.querySelector(".pv-card")!;
    expect(card.textContent).toContain("Alpha");
    expect(card.textContent).toContain("2 conversations");
    expect(card.textContent).toContain("3 awaiting you");
  });

  it("says one conversation in the singular", () => {
    mount({
      projects: [{ path: "/w/alpha", name: "Alpha", exists: true }],
      sessions: [session({ workspace: "/w/alpha" })],
    });

    expect(document.querySelector(".pv-card")!.textContent).toContain("1 conversation");
  });

  it("does not count archived conversations", () => {
    mount({
      projects: [{ path: "/w/alpha", name: "Alpha", exists: true }],
      sessions: [session({ workspace: "/w/alpha", archived: true, attention: 9 })],
    });

    const card = document.querySelector(".pv-card")!;
    expect(card.textContent).toContain("0 conversations");
    expect(card.textContent).not.toContain("awaiting");
  });

  it("marks a project whose folder is gone", () => {
    mount({ projects: [{ path: "/w/gone", name: "Gone", exists: false }] });

    expect(document.querySelector(".pv-missing")!.textContent).toBe("missing");
  });

  it("says so when a project has no activity rather than printing a fake time", () => {
    mount({ projects: [{ path: "/w/new", name: "New", exists: true }] });

    expect(document.querySelector(".pv-card")!.textContent).toContain("no activity yet");
  });

  it("orders the most recently worked-in project first", () => {
    mount({
      projects: [
        { path: "/w/old", name: "Old", exists: true },
        { path: "/w/fresh", name: "Fresh", exists: true },
      ],
      sessions: [
        session({ workspace: "/w/old", updated_at: "2026-08-01T00:00:00Z" }),
        session({ workspace: "/w/fresh", updated_at: "2026-08-25T00:00:00Z" }),
      ],
    });

    const names = [...document.querySelectorAll(".pv-card-name")].map((n) => n.textContent);
    expect(names).toEqual(["Fresh", "Old"]);
  });

  it("filters by name or path", () => {
    mount({
      projects: [
        { path: "/w/alpha", name: "Alpha", exists: true },
        { path: "/srv/beta", name: "Beta", exists: true },
      ],
    });

    fireEvent.change(screen.getByLabelText("Search projects"), { target: { value: "srv" } });

    const names = [...document.querySelectorAll(".pv-card-name")].map((n) => n.textContent);
    expect(names).toEqual(["Beta"]);
  });

  it("says nothing matched rather than showing an empty grid", () => {
    mount({ projects: [{ path: "/w/alpha", name: "Alpha", exists: true }] });

    fireEvent.change(screen.getByLabelText("Search projects"), { target: { value: "zzz" } });

    expect(screen.getByText(/Nothing matches/).textContent).toContain("zzz");
    expect(document.querySelectorAll(".pv-card").length).toBe(0);
  });

  it("opens the project that was clicked", () => {
    const opened: string[] = [];
    mount({
      projects: [{ path: "/w/alpha", name: "Alpha", exists: true }],
      onOpenProject: (p) => opened.push(p),
    });

    fireEvent.click(document.querySelector(".pv-card")!);

    expect(opened).toEqual(["/w/alpha"]);
  });

  it("marks the project currently being worked in", () => {
    mount({
      projects: [
        { path: "/w/alpha", name: "Alpha", exists: true },
        { path: "/w/beta", name: "Beta", exists: true },
      ],
      activeWorkspace: "/w/beta",
    });

    const on = document.querySelectorAll(".pv-card.on");
    expect(on.length).toBe(1);
    expect(on[0].textContent).toContain("Beta");
  });

  it("starting a new project calls through", () => {
    const onNewProject = vi.fn();
    mount({ onNewProject });

    fireEvent.click(screen.getByTestId("projects-new"));

    expect(onNewProject).toHaveBeenCalledTimes(1);
  });
});
