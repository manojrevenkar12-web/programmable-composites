import { load } from "../../shared/data";
import { Figure } from "../../shared/ui/Figure";
import { ErrorState, Skeleton } from "../../shared/ui/States";
import { useResource } from "../../shared/useResource";

const pct = (v: number | null | undefined, d = 0) => (v === null || v === undefined ? "–" : `${v.toFixed(d)}%`);
const DESIGN = ["random-search", "simulator-ga", "surrogate-trusted", "surrogate-verified", "inverse-model", "platform", "platform-pessimistic", "platform-explore", "platform-raw-features", "platform-no-retrain", "platform-no-inverse"];

export function ResultsPage() {
  const res = useResource(load.results);
  if (res.status === "loading") return <Skeleton rows={8} label="evidence" />;
  if (res.status === "error") return <ErrorState what="evidence" error={res.error} onRetry={res.reload} />;
  const r = res.data;
  const ens = r.surrogates["deep-ensemble"];
  const speed = (r.simulator_ms_per_design * 1000) / ((ens.microseconds_per_design ?? 1) + r.feature_encoding_us);
  return (
    <section aria-labelledby="ev-h">
      <h1 id="ev-h" className="text-3xl font-semibold tracking-tight">Evidence</h1>
      <p className="mt-2 max-w-2xl text-graphite">Simulated world with hidden truth, dev seeds {r.seeds.join(", ")}. Every method saw the same designs, budget and luck. The held-out column was run once and locked; there the inverse-model seeding hurt the platform, and the variant without it did best.</p>
      <div className="mt-8 grid-tiles">
        <Figure label="Surrogate buckling error (median)" value={pct(ens.buckling_error_pct, 1)} tone="cobalt" />
        <Figure label="Faster than the plate simulation" value={`${speed.toFixed(0)}×`} />
        <Figure label="Requests met by the platform (dev)" value={pct(r.design.platform.success_pct)} tone="ok" />
        <Figure label="Designs handed over that fail (dev and held-out)" value={pct(r.design.platform.false_claim_pct)} tone={r.design.platform.false_claim_pct ? "fail" : "ok"} />
      </div>
      <div className="mt-gutter card overflow-x-auto">
        <p className="eyebrow">Inverse design, 40 simulations per request</p>
        <table className="mt-4 w-full text-left text-sm">
          <thead><tr className="eyebrow"><th className="py-2 font-normal">Method</th><th className="font-normal">Requests met</th><th className="font-normal">False claims</th><th className="font-normal">Mass above best known</th>{r.heldout_design && <th className="font-normal">Held-out: met · false claims</th>}</tr></thead>
          <tbody>
            {DESIGN.map((k) => (
              <tr key={k} className={`border-t border-rule-soft ${k === "platform" ? "font-medium text-cobalt" : ""}`}>
                <td className="py-2 font-mono text-micro">{k}</td>
                <td className="font-mono">{pct(r.design[k].success_pct)}</td>
                <td className={`font-mono ${r.design[k].false_claim_pct ? "text-fail" : ""}`}>{pct(r.design[k].false_claim_pct)}</td>
                <td className="font-mono">{pct(r.design[k].mean_mass_gap_pct, 1)}</td>
                {r.heldout_design && (
                  <td className="font-mono">{pct(r.heldout_design[k].success_pct)} · <span className={r.heldout_design[k].false_claim_pct ? "text-fail" : ""}>{pct(r.heldout_design[k].false_claim_pct)}</span></td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
