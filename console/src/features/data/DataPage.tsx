import { motion } from "framer-motion";
import { useState } from "react";
import { load, type Verdict } from "../../shared/data";
import { dur, ease } from "../../shared/motion";
import { Figure } from "../../shared/ui/Figure";
import { Segmented } from "../../shared/ui/Segmented";
import { Empty, ErrorState, Skeleton } from "../../shared/ui/States";
import { useResource } from "../../shared/useResource";

const REASON: Record<string, string> = {
  control_chart: "Machine drifted that day (reference coupon out of limits)",
  lineage: "Specimen points at an unregistered batch",
  duplicate_specimen: "Specimen tested twice",
  calibration_expired: "Machine calibration expired",
  implausible_ratio: "Strength / modulus ratio impossible (columns swapped?)",
  wrong_standard: "Superseded test standard",
};
const label = (r: string) => REASON[r] ?? r.replace("out_of_range:", "Out of physical range: ").replace(/_/g, " ");

export function DataPage() {
  const res = useResource(load.data);
  const [view, setView] = useState<"quarantined" | "flagged">("quarantined");
  if (res.status === "loading") return <Skeleton rows={6} label="test data" />;
  if (res.status === "error") return <ErrorState what="test data" error={res.error} onRetry={res.reload} />;
  const d = res.data;
  const items = d.items.filter((v: Verdict) => (view === "quarantined" ? v.status === "quarantined" : v.flags.length > 0));
  const reasons = Object.entries(d.reasons).sort((a, b) => b[1] - a[1]);
  const peak = Math.max(1, ...reasons.map(([, n]) => n));
  return (
    <section aria-labelledby="data-h">
      <h1 id="data-h" className="text-3xl font-semibold tracking-tight">Test data</h1>
      <p className="mt-2 max-w-2xl text-graphite">
        Every result from the lab's machines passes contracts before anyone analyses it or trains a model on it.
        Broken records are quarantined with a reason; records that only disagree with the model are accepted and flagged.
      </p>
      <div className="mt-8 grid-tiles">
        <Figure label="Accepted" value={d.accepted.toLocaleString("en")} tone="ok" />
        <Figure label="Quarantined" value={d.quarantined.toLocaleString("en")} tone="fail" />
        <Figure label="Accepted, flagged for review" value={d.flagged.toLocaleString("en")} tone="amber" />
      </div>
      <div className="mt-gutter grid-console">
        <div className="card">
          <p className="eyebrow">Why records were quarantined</p>
          <ul className="mt-4 space-y-3">
            {reasons.map(([r, n]) => (
              <li key={r}>
                <div className="flex justify-between gap-3 text-sm"><span className="text-graphite">{label(r)}</span><span className="font-mono">{n}</span></div>
                <div className="mt-1 h-1.5 rounded bg-rule-soft">
                  <motion.div className="h-full rounded bg-fail/70" initial={{ width: 0 }} animate={{ width: `${(100 * n) / peak}%` }} transition={{ duration: dur.emphasis, ease: ease.out }} />
                </div>
              </li>
            ))}
          </ul>
        </div>
        <div className="card">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="eyebrow">Records to look at</p>
            <Segmented label="Record list" value={view} onChange={setView} options={[{ value: "quarantined", label: "Quarantined" }, { value: "flagged", label: "Flagged" }]} />
          </div>
          {items.length === 0 ? (
            <div className="mt-4"><Empty title={view === "flagged" ? "Nothing flagged" : "Nothing quarantined"} /></div>
          ) : (
            <div className="mt-4 max-h-[28rem] overflow-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 bg-sheet"><tr className="eyebrow"><th className="py-2 pr-3 font-normal">Record</th><th className="pr-3 font-normal">Test</th><th className="pr-3 font-normal">Machine · day</th><th className="font-normal">Reason</th></tr></thead>
                <tbody>
                  {items.slice(0, 80).map((v) => (
                    <tr key={v.record_id} className="border-t border-rule-soft align-top">
                      <td className="py-2 pr-3 font-mono text-micro">{v.specimen_id}</td>
                      <td className="pr-3 font-mono text-micro text-graphite">{v.test_type}</td>
                      <td className="pr-3 font-mono text-micro text-graphite">{v.machine_id} · {v.test_date.slice(5)}</td>
                      <td className="text-graphite">{(view === "quarantined" ? v.reasons : v.flags).map(label).join("; ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
