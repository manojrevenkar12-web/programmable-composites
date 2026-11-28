import { motion } from "framer-motion";
import { load } from "../../shared/data";
import { STAGGER, dur, ease } from "../../shared/motion";
import { Empty, ErrorState, Skeleton } from "../../shared/ui/States";
import { useResource } from "../../shared/useResource";
import { SigmaChart } from "./SigmaChart";

export function LabPage() {
  const res = useResource(load.lab);
  if (res.status === "loading") return <Skeleton rows={6} label="the lab campaign" />;
  if (res.status === "error") return <ErrorState what="the lab campaign" error={res.error} onRetry={res.reload} />;
  const lab = res.data;
  const made = lab.log.length, failed = lab.log.filter((m) => !m.processable).length;
  return (
    <section aria-labelledby="lab-h">
      <h1 id="lab-h" className="text-3xl font-semibold tracking-tight">Lab assistant</h1>
      <p className="mt-2 max-w-2xl text-graphite">
        Goal: conductive through the thickness (≥ {lab.spec.log10_sigma_z.min} log S/m) while keeping interlaminar shear
        strength ≥ {lab.spec.ilss_mpa.min} MPa, with as little nano-filler as possible. The assistant learns from every
        specimen, starting from the micromechanics prediction, and proposes the next three.
      </p>
      <div className="mt-8 grid-console">
        <div className="card">
          <div className="flex items-baseline justify-between">
            <p className="eyebrow">Campaign so far</p>
            <p className="font-mono text-micro text-pencil">{made} specimens · {failed} not infusable</p>
          </div>
          <div className="mt-4">{made ? <SigmaChart lab={lab} /> : <Empty title="No specimens yet" />}</div>
        </div>
        <div className="card">
          <p className="eyebrow">Make these next</p>
          {lab.recommendations.length === 0 ? (
            <div className="mt-4"><Empty title="Nothing to recommend">Two infusable specimens are needed first.</Empty></div>
          ) : (
            <motion.ol className="mt-4 space-y-4" initial="initial" animate="animate" variants={{ animate: { transition: { staggerChildren: STAGGER * 2 } } }}>
              {lab.recommendations.map((r, i) => (
                <motion.li key={r.label} variants={{ initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0, transition: { duration: dur.standard, ease: ease.out } } }}
                  className="rounded-card border border-rule p-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <p className="font-medium"><span className="mr-2 font-mono text-pencil">{i + 1}</span>{r.label}</p>
                    <p className="font-mono text-sm text-cobalt">P(meets spec) {(r.p_meets_spec * 100).toFixed(0)}%</p>
                  </div>
                  <div className="mt-3 h-1.5 overflow-hidden rounded bg-rule-soft" aria-hidden>
                    <motion.div className="h-full bg-cobalt" initial={{ width: 0 }} animate={{ width: `${r.p_meets_spec * 100}%` }} transition={{ duration: dur.emphasis, ease: ease.out }} />
                  </div>
                  <dl className="mt-3 grid grid-cols-3 gap-2 font-mono text-micro text-graphite">
                    <div><dt className="text-pencil">conductivity</dt><dd>{r.expected_log10_sigma_z.toFixed(2)} (model {r.physics_prior_log10_sigma_z.toFixed(2)})</dd></div>
                    <div><dt className="text-pencil">ILSS</dt><dd>{r.expected_ilss_mpa.toFixed(0)} MPa</dd></div>
                    <div><dt className="text-pencil">infusable</dt><dd>{(r.p_processable * 100).toFixed(0)}%</dd></div>
                  </dl>
                </motion.li>
              ))}
            </motion.ol>
          )}
        </div>
      </div>
    </section>
  );
}
