import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const design = {
  methods: { platform: { success_pct: 95, false_claim_pct: 0, mean_mass_gap_pct: 1.2, simulations_per_request: 40 } },
  specs: [{
    name: "wing-skin-bay", note: "Upper skin", panel: { a: 450, b: 220, Nx: -55, Ny: -8, Nxy: 12 },
    require: { buckling_factor: { min: 1, max: null } }, minimise: "areal_mass",
    result: { met: true, simulations: 40, seconds: 8, margins: { buckling_factor: 0.04 },
      verified_performance: { areal_mass: 3.7, thickness_mm: 2.5, buckling_factor: 1.04 },
      design: { label: "carbon-hs/epoxy-std, Vf 0.60, [+45/-45/0/90]s", fibre: "carbon-hs", matrix: "epoxy-std", filler: "none", filler_wt: 0, Vf: 0.6, interface: 0.9, half_layup: [45, -45, 0, 90], plies: 8 } },
  }],
};

function mockFetch(payload: unknown, ok = true) {
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok, status: ok ? 200 : 500, json: async () => payload })));
}

describe("console", () => {
  beforeEach(() => { window.location.hash = "#/design"; });
  afterEach(() => vi.unstubAllGlobals());

  it("shows a skeleton, then the verified design with its ply stack and margins", async () => {
    mockFetch(design);
    render(<App />);
    expect(screen.getByRole("status", { name: /loading design requests/i })).toBeInTheDocument();
    expect(await screen.findByText(/carbon-hs\/epoxy-std/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Stacking sequence \[\+45°\/−45°\/0°\/90°\]s/)).toBeInTheDocument();
    expect(screen.getByText("met")).toBeInTheDocument();
  });

  it("offers a retry when loading fails", async () => {
    mockFetch({}, false);
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not load design requests/i);
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });

  it("says so when no design met the requirements", async () => {
    mockFetch({ ...design, specs: [{ ...design.specs[0], result: { met: false, simulations: 40, seconds: 8, design: null, verified_performance: null, margins: null } }] });
    render(<App />);
    expect(await screen.findByText(/no design met every requirement/i)).toBeInTheDocument();
  });

  it("lists lab recommendations with their probability", async () => {
    window.location.hash = "#/lab";
    mockFetch({ spec: { log10_sigma_z: { min: 1.2 }, ilss_mpa: { min: 54 } },
      log: [{ filler: "cnt", filler_wt: 1, dispersion_min: 20, processable: true, log10_sigma_z: 1.3, ilss_mpa: 57, day: 1 }],
      prior: [{ filler: "cnt", filler_wt: 1, log10_sigma_z: 1.6 }],
      recommendations: [{ label: "0.90 wt% cnt, 22 min dispersion", formulation: { filler: "cnt", filler_wt: 0.9, dispersion_min: 22 }, p_meets_spec: 0.72, expected_log10_sigma_z: 1.3, expected_ilss_mpa: 57, p_processable: 0.98, physics_prior_log10_sigma_z: 1.6, reason: "" }] });
    render(<App />);
    expect(await screen.findByText("0.90 wt% cnt, 22 min dispersion")).toBeInTheDocument();
    expect(screen.getByText(/P\(meets spec\) 72%/)).toBeInTheDocument();
  });

  it("shows an empty quarantine list honestly", async () => {
    window.location.hash = "#/data";
    mockFetch({ accepted: 10, quarantined: 0, flagged: 0, reasons: {}, items: [] });
    render(<App />);
    expect(await screen.findByText("Nothing quarantined")).toBeInTheDocument();
  });
});
