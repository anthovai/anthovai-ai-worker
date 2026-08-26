import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { AnthovaiQuickstart } from "./AnthovaiQuickstart";

function stubFetch(connected: string[] = []) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.includes("/v1/connectors")) {
        return {
          ok: true,
          json: async () => ({
            connectors: ["gmail", "hubspot", "line", "facebook", "instagram", "linear", "slack", "google_drive", "google_calendar"].map(
              (name) => ({ name, title: name, connected: connected.includes(name), logo: name, brand_color: "#000", tools: [] }),
            ),
          }),
        } as Response;
      }
      return { ok: true, json: async () => ({}) } as Response;
    }),
  );
}

function mount(over: Partial<Parameters<typeof AnthovaiQuickstart>[0]> = {}) {
  return render(
    <AnthovaiQuickstart
      busy={over.busy ?? false}
      onCreate={over.onCreate ?? (() => {})}
      existingTitles={over.existingTitles ?? new Set()}
      onOpenIntegrations={over.onOpenIntegrations}
    />,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("The department template grid", () => {
  it("shows one card per department, each naming its cadence", () => {
    stubFetch();
    mount();

    for (const key of ["sales", "admin", "marketing", "hr", "support", "finance", "strategy"]) {
      expect(screen.getByTestId(`anv-template-${key}`)).toBeTruthy();
    }
    expect(screen.getByTestId("anv-template-support").textContent).toContain("08:00 & 13:00");
    expect(screen.getByTestId("anv-template-strategy").textContent).toContain(
      "No connections needed",
    );
  });

  it("creates the picked template bound to its worker", () => {
    stubFetch();
    const created: any[] = [];
    mount({ onCreate: (p) => created.push(p) });

    fireEvent.click(screen.getByTestId("anv-template-hr"));
    expect(screen.getByTestId("anv-configure").textContent).toContain("HR Worker");
    fireEvent.click(screen.getByTestId("anv-create"));

    expect(created).toHaveLength(1);
    expect(created[0].agent).toBe("anthovai-hr");
    expect(created[0].title).toBe("HR: applicant screening sweep");
    expect(created[0].cron).toBe("0 9 * * 1-5");
  });

  it("marks an already-installed job Installed and refuses to create a twin", () => {
    stubFetch();
    const created: any[] = [];
    mount({
      onCreate: (p) => created.push(p),
      existingTitles: new Set(["Sales: morning lead & follow-up sweep"]),
    });

    const card = screen.getByTestId("anv-template-sales") as HTMLButtonElement;
    expect(card.textContent).toContain("Installed");
    expect(card.disabled).toBe(true);
    fireEvent.click(card);

    expect(screen.queryByTestId("anv-configure")).toBeNull();
    expect(created).toHaveLength(0);
  });

  it("uses the exact titles the roster script uses, so the two never duplicate", async () => {
    // The contract with anthovai/setup_automations.py: match-by-title. The cards
    // RENDER short display names, but the create payload and the lookup key stay
    // the full titles — if one drifts, installing from both surfaces creates twins.
    const { TEMPLATE_BY_TITLE } = await import("./AnthovaiQuickstart");

    expect(Object.keys(TEMPLATE_BY_TITLE).sort()).toEqual(
      [
        "Sales: morning lead & follow-up sweep",
        "Admin: daily operations brief",
        "Marketing: weekly content plan",
        "HR: applicant screening sweep",
        "Support: bug report triage",
        "Finance: receivables & deadline check",
        "Strategy: Friday pipeline & capacity report",
      ].sort(),
    );
  });
});

describe("The configure card recommends connectors like the original", () => {
  it("lists each recommended connector with its why and connection state", async () => {
    stubFetch(["gmail"]); // gmail connected, the rest not
    mount();

    fireEvent.click(screen.getByTestId("anv-template-sales"));
    const card = await screen.findByTestId("anv-configure");

    expect(card.textContent).toContain("read inbound leads and existing-client threads");
    expect(card.textContent).toContain("track every lead's stage in the pipeline");
    expect(card.textContent).toContain("✓ Connected"); // gmail
    expect(screen.getByTestId("anv-setup-hubspot")).toBeTruthy(); // not connected → Set up
    expect(screen.queryByTestId("anv-setup-gmail")).toBeNull(); // connected → no button
  });

  it("Set up jumps to the Connectors surface", async () => {
    stubFetch();
    const jumps: number[] = [];
    mount({ onOpenIntegrations: () => jumps.push(1) });

    fireEvent.click(screen.getByTestId("anv-template-hr"));
    fireEvent.click(await screen.findByTestId("anv-setup-gmail"));

    expect(jumps).toEqual([1]);
  });

  it("a no-connections template shows no recommend rows and still creates", async () => {
    stubFetch();
    const created: any[] = [];
    mount({ onCreate: (p) => created.push(p) });

    fireEvent.click(screen.getByTestId("anv-template-strategy"));
    const card = await screen.findByTestId("anv-configure");
    expect(card.querySelectorAll("[data-testid^='anv-setup-']").length).toBe(0);
    fireEvent.click(screen.getByTestId("anv-create"));

    expect(created).toHaveLength(1);
    expect(created[0].agent).toBe("anthovai-strategy");
  });
});
