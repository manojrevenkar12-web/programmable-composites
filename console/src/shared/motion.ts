/** Motion tokens for Framer Motion. Entrances decelerate, exits accelerate and are shorter. */
export const dur = { instant: 0.1, quick: 0.16, standard: 0.26, emphasis: 0.42 } as const;
export const ease = { out: [0.2, 0, 0, 1], in: [0.4, 0, 1, 1], move: [0.4, 0, 0.2, 1] } as const;
export const STAGGER = 0.04;
export const TRAVEL = 8;

export const rise = {
  initial: { opacity: 0, y: TRAVEL },
  animate: { opacity: 1, y: 0, transition: { duration: dur.standard, ease: ease.out } },
  exit: { opacity: 0, y: -TRAVEL / 2, transition: { duration: dur.quick, ease: ease.in } },
};

export const list = {
  animate: { transition: { staggerChildren: STAGGER } },
};
