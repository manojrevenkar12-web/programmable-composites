"""Inverse model: a conditional VAE that proposes designs from performance requirements.

Designs are represented continuously (material one-hots, fractions, ply count and lamination
parameters) and decoded back to a valid stacking sequence by nearest lamination parameters in a
library of rule-satisfying stacks. Conditions are partially masked during training, so a request
can fix only what the requirement fixes (buckling, conductivity, ...) and leave the rest free."""

from __future__ import annotations

import random
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn

from pcomp.physics.design import Design, Panel, Rules, lamination_parameters
from pcomp.surrogate.features import FIBRES, FILLERS, MATRICES, panel_features

N_CAT = len(FIBRES) + len(MATRICES) + len(FILLERS)


def design_vector(d: Design) -> np.ndarray:
    cats = [float(d.fibre == f) for f in FIBRES] + [float(d.matrix == m) for m in MATRICES] + \
           [float(d.filler == f) for f in FILLERS]
    cont = [d.filler_wt / 3.0, (d.Vf - 0.45) / 0.2, (d.interface - 0.6) / 0.4, (len(d.half_layup) - 4) / 8.0]
    return np.array(cats + cont + lamination_parameters(d.half_layup).tolist(), dtype=np.float32)


def panel_vector(p: Panel) -> np.ndarray:
    return np.array(panel_features(p), dtype=np.float32)


class StackLibrary:
    """Valid half-stacks by ply count, searchable by lamination parameters."""

    def __init__(self, rules: Rules, per_size: int = 1500, seed: int = 0):
        rng = random.Random(seed)
        self.by_n: dict[int, tuple[list[tuple[int, ...]], np.ndarray]] = {}
        for n in range(rules.min_half, rules.max_half + 1):
            stacks = sorted({rules.random_half(rng, n) for _ in range(per_size)})
            self.by_n[n] = (stacks, np.stack([lamination_parameters(s) for s in stacks]))

    def nearest(self, n: int, lp: np.ndarray) -> tuple[int, ...]:
        n = min(max(n, min(self.by_n)), max(self.by_n))
        stacks, lps = self.by_n[n]
        return stacks[int(np.argmin(((lps - lp) ** 2).sum(1)))]


class _Net(nn.Module):
    def __init__(self, d_x: int, d_c: int, latent: int, hidden: int):
        super().__init__()
        self.enc = nn.Sequential(nn.Linear(d_x + d_c, hidden), nn.SiLU(), nn.Linear(hidden, hidden), nn.SiLU(),
                                 nn.Linear(hidden, 2 * latent))
        self.dec = nn.Sequential(nn.Linear(latent + d_c, hidden), nn.SiLU(), nn.Linear(hidden, hidden), nn.SiLU(),
                                 nn.Linear(hidden, d_x))
        self.latent = latent


@dataclass
class CVAESettings:
    latent: int = 2
    hidden: int = 192
    epochs: int = 300
    lr: float = 2e-3
    beta: float = 2.0
    mask_p: float = 0.5
    seed: int = 0


class InverseModel:
    def __init__(self, settings: CVAESettings | None = None):
        self.s = settings or CVAESettings()

    def fit(self, designs: list[Design], panels: list[Panel], Y: np.ndarray, mass: np.ndarray) -> InverseModel:
        torch.manual_seed(self.s.seed)
        X = np.stack([design_vector(d) for d in designs])
        P = np.stack([panel_vector(p) for p in panels])
        perf = np.hstack([Y, mass[:, None]])
        self.p_mu, self.p_sd = perf.mean(0), perf.std(0) + 1e-6
        self.n_perf = perf.shape[1]
        perf_n = (perf - self.p_mu) / self.p_sd
        self.net = _Net(X.shape[1], 2 * self.n_perf + P.shape[1], self.s.latent, self.s.hidden)
        Xt, Pt, Ft = (torch.tensor(a, dtype=torch.float32) for a in (X, P, perf_n))
        g = torch.Generator().manual_seed(self.s.seed)
        opt = torch.optim.Adam(self.net.parameters(), lr=self.s.lr)
        n = len(Xt)
        for _ in range(self.s.epochs):
            order = torch.randperm(n, generator=g)
            for i in range(0, n, 256):
                idx = order[i:i + 256]
                mask = (torch.rand(len(idx), self.n_perf, generator=g) > self.s.mask_p).float()
                c = torch.cat([Ft[idx] * mask, mask, Pt[idx]], 1)
                h = self.net.enc(torch.cat([Xt[idx], c], 1))
                mu, logvar = h[:, :self.s.latent], h[:, self.s.latent:].clamp(-8, 8)
                z = mu + torch.randn(mu.shape, generator=g) * (0.5 * logvar).exp()
                out = self.net.dec(torch.cat([z, c], 1))
                ce = sum(nn.functional.cross_entropy(out[:, a:b], Xt[idx, a:b].argmax(1))
                         for a, b in ((0, 3), (3, 5), (5, 8)))
                mse = ((out[:, N_CAT:] - Xt[idx, N_CAT:]) ** 2).mean()
                kl = -0.5 * (1 + logvar - mu**2 - logvar.exp()).sum(1).mean()
                loss = ce + mse + self.s.beta * kl
                opt.zero_grad()
                loss.backward()
                opt.step()
        return self

    @torch.no_grad()
    def sample(self, panel: Panel, wanted: dict[int, float], k: int, library: StackLibrary, seed: int) -> list[Design]:
        """wanted: index into the performance vector -> target value in raw units (log space for factors)."""
        g = torch.Generator().manual_seed(seed)
        vals = np.zeros(self.n_perf, dtype=np.float32)
        mask = np.zeros(self.n_perf, dtype=np.float32)
        for i, v in wanted.items():
            vals[i] = (v - self.p_mu[i]) / self.p_sd[i]
            mask[i] = 1.0
        c = torch.tensor(np.concatenate([vals * mask, mask, panel_vector(panel)]), dtype=torch.float32).repeat(k, 1)
        z = torch.randn(k, self.s.latent, generator=g)
        out = self.net.dec(torch.cat([z, c], 1))
        # categories are drawn from the decoder's probabilities, not argmax, to keep proposals diverse
        picks = [torch.multinomial(torch.softmax(out[:, a:b], 1), 1, generator=g).squeeze(1).numpy()
                 for a, b in ((0, 3), (3, 5), (5, 8))]
        out = out.numpy()
        designs = []
        for i, row in enumerate(out):
            fibre = FIBRES[int(picks[0][i])]
            matrix = MATRICES[int(picks[1][i])]
            filler = FILLERS[int(picks[2][i])]
            w = float(np.clip(row[8] * 3.0, 0.0, 3.0))
            vf = float(np.clip(0.45 + row[9] * 0.2, 0.45, 0.65))
            iface = float(np.clip(0.6 + row[10] * 0.4, 0.6, 1.0))
            n_half = int(round(4 + float(np.clip(row[11], 0, 1)) * 8))
            half = library.nearest(n_half, row[12:20])
            if filler == "none" or w < 0.05:
                filler, w = "none", 0.0
            designs.append(Design(fibre, matrix, filler, round(w, 3), round(vf, 4), round(iface, 4), half))
        return designs
