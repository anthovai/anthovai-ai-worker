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
    // The contract with anthovai/setup_automations.py: match-by-title. If a card's
    // title drifts, installing from both surfaces creates twins silently.
    stubFetch();
    mount();

    const expected = [
      "Sales: morning lead & follow-up sweep",
      "Admin: daily operations brief",
      "Marketing: weekly content plan",
      "HR: applicant screening sweep",
      "Support: bug report triage",
      "Finance: receivables & deadline check",
      "Strategy: Friday pipeline & capacity report",
    ];
    for (const title of expected) {
      expect(screen.getByText(title)).toBeTruthy();
    }
  });
});
