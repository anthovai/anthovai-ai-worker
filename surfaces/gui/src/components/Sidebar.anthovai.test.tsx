import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Sidebar } from "./Sidebar";
import type { SessionInfo } from "../types";
import type { RecentWorkspace } from "../api";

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
  projects: [] as RecentWorkspace[],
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
  onOpenProjects: noop,
  projectsActive: false,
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

describe("The sidebar is one conversation list, with Projects as a nav row", () => {
  it("defaults to one combined conversation list, not a per-worker accordion", async () => {
    mount();

    expect(await screen.findByText("August exceptions")).toBeTruthy();
  });

  it("puts Projects in the nav rather than listing folders in the column", async () => {
    mount();

    const row = await screen.findByTestId("nav-projects");
    expect(row.textContent).toContain("Projects");
    expect(screen.queryByTestId("projects-band")).toBeNull();
  });

  it("counts the projects beside the row", async () => {
    mount({
      projects: [
        { path: "/w/alpha", name: "Alpha", exists: true },
        { path: "/w/beta", name: "Beta", exists: true },
      ],
    });

    const row = await screen.findByTestId("nav-projects");
    expect(row.textContent).toContain("2");
  });

  it("shows no count when there are no projects", async () => {
    mount();

    const row = await screen.findByTestId("nav-projects");
    expect(row.textContent).toBe("Projects");
  });

  it("opens the Projects surface when clicked", async () => {
    const onOpenProjects = vi.fn();
    mount({ onOpenProjects });

    fireEvent.click(await screen.findByTestId("nav-projects"));

    expect(onOpenProjects).toHaveBeenCalledTimes(1);
  });
});

describe("Upstream's cloud is not offered from our sidebar", () => {
  it("has no OpenWorker Cloud sign-in row", async () => {
    mount();

    fireEvent.click(await screen.findByLabelText(/^Account:/));
    expect(await screen.findByTestId("account-menu")).toBeTruthy();
    expect(screen.queryByTestId("account-sign-in")).toBeNull();
    expect(screen.queryByText(/OpenWorker Cloud/)).toBeNull();
  });
});
