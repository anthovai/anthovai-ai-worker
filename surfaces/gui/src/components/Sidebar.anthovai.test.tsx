import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Sidebar } from "./Sidebar";
import type { SessionInfo } from "../types";

// Anthovai's own sidebar expectations, kept out of upstream's Sidebar.test.tsx so a fetch
// from upstream never has to be merged against them.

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

const PERSONAS = {
  personas: [
    { id: "cowork", name: "Coworker", icon: "cowork", tagline: "general", requires_folder: false, enabled: true, surfaced: true, default: true },
    { id: "anthovai-operations", name: "Anthovai Operations Worker", icon: "cowork", tagline: "office work", requires_folder: false, enabled: true, surfaced: true, default: false },
  ],
};

const sessions: SessionInfo[] = [
  {
    session_id: "s-ops",
    title: "August exceptions",
    workspace: "/w",
    agent: "anthovai-operations",
    model: "m",
    mode: "interactive",
    updated_at: "2026-08-25T09:00:00Z",
    messages: 4,
    attention: 2,
  } as SessionInfo,
];

const noop = () => {};
const baseProps = {
  agent: "cowork",
  workspace: "/w",
  surfaces: {} as any,
  sessions,
  projects: [],
  activeSession: "",
  onSwitchAgent: noop,
  onNewSession: noop,
  onSelectSession: noop,
  onNewProject: noop,
  onRenameSession: noop,
  onDeleteSession: noop,
  onArchiveSession: noop,
  onTogglePin: noop,
  onManage: noop,
  onOpenPersona: noop,
  onOpenScheduled: noop,
  onOpenAutomation: noop,
  onOpenIntegrations: noop,
  onOpenAudit: noop,
  onOpenInbox: noop,
  scheduledActive: false,
  integrationsActive: false,
  auditActive: false,
  inboxActive: false,
};

function mount(over: Partial<typeof baseProps> = {}) {
  stubFetch([
    { match: "/v1/personas", json: PERSONAS },
    { match: "/v1/automations", json: { tasks: [] } },
    { match: "/v1/settings", json: {} },
    { match: "/v1/cloud", json: {} },
  ]);
  return render(<Sidebar {...baseProps} {...over} />);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Approvals is a permanent nav row", () => {
  it("is there before anything has ever been parked", async () => {
    mount({ sessions: [] });

    const row = await screen.findByTestId("nav-approvals");
    expect(row.textContent).toContain("Approvals");
  });

  it("carries the count of what is awaiting a person", async () => {
    mount();

    const row = await screen.findByTestId("nav-approvals");
    await waitFor(() => expect(row.getAttribute("aria-label")).toBe("Approvals — 2 awaiting you"));
    expect(row.textContent).toContain("2");
  });

  it("shows no count when nothing is waiting, and still says Approvals", async () => {
    mount({ sessions: [] });

    const row = await screen.findByTestId("nav-approvals");
    expect(row.getAttribute("aria-label")).toBe("Approvals");
    expect(row.textContent).toBe("Approvals");
  });

  it("opens the approvals surface when clicked", async () => {
    const onOpenInbox = vi.fn();
    mount({ onOpenInbox });

    fireEvent.click(await screen.findByTestId("nav-approvals"));

    expect(onOpenInbox).toHaveBeenCalledTimes(1);
  });

  it("replaced the account-row chip rather than sitting beside it", async () => {
    mount();

    await screen.findByTestId("nav-approvals");
    expect(screen.queryByTestId("inbox-chip")).toBeNull();
  });
});

describe("The nav is the roster", () => {
  it("defaults to grouping work under the worker that owns it", async () => {
    mount();

    // Every surfaced worker is a group header; the conversation is nested, not top-level.
    expect(await screen.findByText("Anthovai Operations Worker")).toBeTruthy();
    expect(screen.getByText("Coworker")).toBeTruthy();
    expect(screen.queryByText("August exceptions")).toBeNull();

    fireEvent.click(screen.getByText("Anthovai Operations Worker"));
    expect(await screen.findByText("August exceptions")).toBeTruthy();
  });

  it("honours an explicit stored preference over the Anthovai default", async () => {
    stubFetch([
      { match: "/v1/personas", json: PERSONAS },
      { match: "/v1/automations", json: { tasks: [] } },
      { match: "/v1/settings", json: { nav_layout: "flat" } },
      { match: "/v1/cloud", json: {} },
    ]);
    render(<Sidebar {...baseProps} />);

    // Flat = the conversation is listed directly, with no worker header to expand first.
    expect(await screen.findByText("August exceptions")).toBeTruthy();
  });
});
