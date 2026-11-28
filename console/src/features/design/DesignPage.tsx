import { AnimatePresence, motion } from "framer-motion";
import { useState } from "react";
import { load } from "../../shared/data";
import { rise } from "../../shared/motion";
import { Empty, ErrorState, Skeleton } from "../../shared/ui/States";
import { Segmented } from "../../shared/ui/Segmented";
import { useResource } from "../../shared/useResource";
import { PanelSketch } from "./PanelSketch";
import { PlyStack } from "./PlyStack";
import { Requirements } from "./Requirements";

export function DesignPage() {
  const res = useResource(load.design);
  const [pick, setPick] = useState<string | null>(null);
  if (res.status === "loading") return <Skeleton rows={6} label="design requests" />;
  if (res.status === "error") return <ErrorState what="design requests" error={res.error} onRetry={res.reload} />;
  const specs = res.data.specs;
  if (!specs.length) return <Empty title="No requirement sets yet">Add one in config/specs/dev.yaml.</Empty>;
  const spec = specs.find((s) => s.name === pick) ?? specs[0];
  const r = spec.result;
  const platform = res.data.methods.platform;
  return (
    <section aria-labelledby="design-h">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 id="design-h" className="text-3xl font-semibold tracking-tight">Inverse design</h1>
          <p className="mt-2 max-w-2xl text-graphite">
            From a panel's requirements to a laminate that meets them. The surrogate searches; every design shown
            here was then checked with the full plate simulation.
          </p>
        </div>
        <Segmented label="Requirement set" value={spec.name} onChange={setPick}
          options={specs.map((s) => ({ value: s.name, label: s.name.replace(/-/g, " ") }))} />
      </div>

      <AnimatePresence mode="wait">
        <motion.div key={spec.name} {...rise} className="mt-8 grid-console">
          <div className="space-y-gutter">
            <div className="card">
              <p className="eyebrow">The request</p>
              <p className="mt-2 text-sm text-graphite">{spec.note}</p>
              <div className="mt-4"><PanelSketch panel={spec.panel} /></div>
            </div>
            <div className="card">
              <p className="eyebrow">Across all dev requests</p>
              <p className="mt-2 text-sm text-graphite">
                The platform met <b className="font-mono text-ink">{platform.success_pct.toFixed(0)}%</b> of requests with{" "}
                <b className="font-mono text-ink">{platform.simulations_per_request.toFixed(0)}</b> simulations each, and handed
                over <b className="font-mono text-ink">{platform.false_claim_pct.toFixed(0)}%</b> designs that failed their check.
              </p>
            </div>
          </div>
          <div className="card">
            {r.design ? (
              <>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="eyebrow">Verified design</p>
                  <p className="font-mono text-micro text-pencil">{r.simulations} simulations · {r.seconds.toFixed(1)} s</p>
                </div>
                <p className="mt-2 font-mono text-sm">{r.design.label}</p>
                <div className="mt-2 flex flex-wrap gap-6">
                  <p><span className="font-mono text-figure text-cobalt">{r.verified_performance!.areal_mass.toFixed(2)}</span> <span className="text-pencil">kg/m²</span></p>
                  <p><span className="font-mono text-figure">{r.design.plies}</span> <span className="text-pencil">plies</span></p>
                  <p><span className="font-mono text-figure">{r.verified_performance!.thickness_mm.toFixed(2)}</span> <span className="text-pencil">mm</span></p>
                </div>
                <div className="mt-6 grid gap-8 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
                  <PlyStack half={r.design.half_layup} />
                  <Requirements require={spec.require} perf={r.verified_performance} margins={r.margins} />
                </div>
              </>
            ) : (
              <Empty title="No design met every requirement within the budget">
                The platform does not hand over a design it has not verified. Raise the budget or relax a requirement.
              </Empty>
            )}
          </div>
        </motion.div>
      </AnimatePresence>
    </section>
  );
}
