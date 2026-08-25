import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { WorkforceHome } from "./WorkforceHome";
import type { SessionInfo } from "../types";

// Same hermetic fetch stub the sidebar tests use: route by URL substring.
function stubFetch(routes: { match: string; json: any }[]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      for (const r of routes) {
        if (url.includes(r.match)) return { ok: true, json: async () => r.json } as Response;
      }
      return { ok: true, json: async () => ({}) } as Response;
    }),
  );
}

const persona = (id: string, name: string, tagline = "") => ({
  id,
  name,
  icon: "cowork",
  tagline,
  requires_folder: false,
  builtin: true,
  tools: [],
  enabled: true,
  surfaced: true,
  default: false,
});

const session = (over: Partial<SessionInfo> & { agent: string }): SessionInfo =>
  ({
    session_id: over.session_id || `s-${Math.random()}`,
    workspace: "/w",
    model: "m",
    mode: "interactive",
    updated_at: "2026-08-25T09:00:00Z",
    messages: 2,
    ...over,
  }) as SessionInfo;

function mount(sessions: SessionInfo[], handlers: Partial<Parameters<typeof WorkforceHome>[0]> = {}) {
  return render(
    <WorkforceHome
      sessions={sessions}
      onStart={handlers.onStart || (() => {})}
      onOpenSession={handlers.onOpenSession || (() => {})}
      onOpenApprovals={handlers.onOpenApprovals || (() => {})}
    />,
  );
}

const PERSONAS = {
  personas: [
    persona("anthovai-operations", "Anthovai Operations Worker", "recurring office work"),
    persona("cowork", "Coworker", "general"),
    { ...persona("hidden", "Hidden"), surfaced: false },
    { ...persona("off", "Disabled"), enabled: false },
  ],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("WorkforceHome", () => {
  it("shows one card per enabled, surfaced worker — never the hidden or disabled ones", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    mount([]);

    await waitFor(() => expect(screen.getByText("Anthovai Operations Worker")).toBeTruthy());
    expect(screen.getByText("Coworker")).toBeTruthy();
    expect(screen.queryByText("Hidden")).toBeNull();
    expect(screen.queryByText("Disabled")).toBeNull();
  });

  it("counts what is awaiting a person across that worker's sessions", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    mount([
      session({ agent: "anthovai-operations", attention: 2 }),
      session({ agent: "anthovai-operations", attention: 1 }),
      session({ agent: "cowork" }),
    ]);

    await waitFor(() => expect(screen.getByText("Waiting on you")).toBeTruthy());
    // 3 awaiting on the ops card, and the same total in the summary strip.
    const summary = screen.getByRole("button", { name: /awaiting you/i });
    expect(summary.textContent).toContain("3");
  });

  it("puts the worker that needs a person first", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    mount([session({ agent: "cowork", attention: 4 })]);

    await waitFor(() => expect(document.querySelectorAll(".wf-card").length).toBe(2));
    const names = [...document.querySelectorAll(".wf-card-name")].map((n) => n.textContent);
    expect(names[0]).toBe("Coworker");
  });

  it("reads working state from liveness when nothing is awaiting", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    mount([session({ agent: "anthovai-operations", liveness: "working" })]);

    await waitFor(() => expect(screen.getByText("Working now")).toBeTruthy());
  });

  it("shows a scheduled worker's next run and marks it scheduled", async () => {
    const next = Math.floor(Date.now() / 1000) + 3600;
    stubFetch([
      { match: "/v1/personas", json: PERSONAS },
      {
        match: "/v1/automations",
        json: { tasks: [{ id: "a1", agent: "anthovai-operations", enabled: true, next_run: next, title: "t", instructions: "", schedule: "", workspace: "/w", last_run: null, last_status: null, run_count: 0, notify_on_completion: false, always_allowed: [] }] },
      },
    ]);
    mount([]);

    await waitFor(() => expect(screen.getByText("Scheduled")).toBeTruthy());
    expect(screen.getAllByText(/in 1h/).length).toBeGreaterThan(0);
  });

  it("an idle worker says so rather than showing a zero that looks like data", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    mount([]);

    await waitFor(() => expect(screen.getAllByText("Idle").length).toBe(2));
    expect(screen.getAllByText("not scheduled").length).toBe(2);
  });

  it("assigning work starts a session with that worker", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    const started: string[] = [];
    mount([], { onStart: (id) => started.push(id) });

    await waitFor(() => expect(screen.getAllByText("Assign work →").length).toBe(2));
    const card = [...document.querySelectorAll(".wf-card")].find((c) =>
      c.textContent?.includes("Anthovai Operations Worker"),
    )!;
    fireEvent.click(card.querySelector(".wf-assign")!);

    expect(started).toEqual(["anthovai-operations"]);
  });

  it("the awaiting-you total is only actionable when there is something to act on", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    const opened: number[] = [];
    mount([], { onOpenApprovals: () => opened.push(1) });

    const summary = await screen.findByRole("button", { name: /awaiting you/i });
    expect((summary as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(summary);
    expect(opened).toEqual([]);
  });

  it("opening a listed piece of work selects that session", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    const opened: string[] = [];
    mount([session({ agent: "cowork", session_id: "s-42", title: "August report" })], {
      onOpenSession: (s) => opened.push(s.session_id),
    });

    const row = await screen.findByTitle("August report");
    fireEvent.click(row);

    expect(opened).toEqual(["s-42"]);
  });

  it("archived sessions do not count as open work", async () => {
    stubFetch([{ match: "/v1/personas", json: PERSONAS }, { match: "/v1/automations", json: { tasks: [] } }]);
    mount([session({ agent: "cowork", archived: true, attention: 5 })]);

    await waitFor(() => expect(document.querySelectorAll(".wf-card").length).toBe(2));
    const summary = screen.getByRole("button", { name: /awaiting you/i });
    expect(summary.textContent).toContain("0");
  });
});
