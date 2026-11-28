"""Deep ensemble of heteroscedastic MLPs (PyTorch): a mean and a variance for every output.

Each member predicts mean and log-variance and is trained with beta-weighted Gaussian negative log-likelihood
from its own initialisation and data order; the ensemble's spread adds model uncertainty to the
members' noise estimates. Inverse design uses mean - k * std as a pessimistic value."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import torch
from torch import nn


@dataclass
class TrainSettings:
    members: int = 5
    hidden: int = 128
    layers: int = 3
    epochs: int = 600
    lr: float = 2e-3
    weight_decay: float = 1e-5
    batch: int = 256
    val_share: float = 0.1
    patience: int = 60
    seed: int = 0
    heteroscedastic: bool = True
    beta_nll: float = 0.5
    extra: dict[str, Any] = field(default_factory=dict)


def _mlp(d_in: int, d_out: int, hidden: int, layers: int) -> nn.Module:
    mods: list[nn.Module] = []
    width = d_in
    for _ in range(layers):
        mods += [nn.Linear(width, hidden), nn.SiLU()]
        width = hidden
    mods.append(nn.Linear(width, d_out))
    return nn.Sequential(*mods)


class Ensemble:
    def __init__(self, settings: TrainSettings | None = None):
        self.s = settings or TrainSettings()
        self.members: list[nn.Module] = []
        self.x_mu = self.x_sd = self.y_mu = self.y_sd = None

    # -- training ---------------------------------------------------------------------------------
    def fit(self, X: np.ndarray, Y: np.ndarray, *, warm_start: bool = False, epochs: int | None = None) -> Ensemble:
        torch.set_num_threads(1)
        if not warm_start or self.x_mu is None:
            self.x_mu, self.x_sd = X.mean(0), X.std(0) + 1e-6
            self.y_mu, self.y_sd = Y.mean(0), Y.std(0) + 1e-6
        Xn = torch.tensor((X - self.x_mu) / self.x_sd, dtype=torch.float32)
        Yn = torch.tensor((Y - self.y_mu) / self.y_sd, dtype=torch.float32)
        d_out = Y.shape[1] * (2 if self.s.heteroscedastic else 1)
        if not warm_start:
            self.members = []
        for k in range(self.s.members):
            g = torch.Generator().manual_seed(self.s.seed * 1000 + k)
            if warm_start and k < len(self.members):
                net = self.members[k]
            else:
                torch.manual_seed(self.s.seed * 1000 + k)
                net = _mlp(X.shape[1], d_out, self.s.hidden, self.s.layers)
            self._train_one(net, Xn, Yn, g, epochs or self.s.epochs)
            if not (warm_start and k < len(self.members)):
                self.members.append(net)
        return self

    def _loss(self, out: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
        if not self.s.heteroscedastic:
            return ((out - y) ** 2).mean()
        d = y.shape[1]
        mu, logvar = out[:, :d], out[:, d:].clamp(-10, 6)
        nll = 0.5 * (logvar + (y - mu) ** 2 / logvar.exp())
        # beta-NLL (Seitzer et al., 2022): weighting by var^beta stops the network from explaining
        # hard targets away as noise instead of fitting them
        return (nll * logvar.exp().detach() ** self.s.beta_nll).mean()

    def _train_one(self, net: nn.Module, X: torch.Tensor, Y: torch.Tensor, g: torch.Generator, epochs: int) -> None:
        n = X.shape[0]
        perm = torch.randperm(n, generator=g)
        n_val = max(1, int(n * self.s.val_share))
        val, tr = perm[:n_val], perm[n_val:]
        opt = torch.optim.AdamW(net.parameters(), lr=self.s.lr, weight_decay=self.s.weight_decay)
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
        best, best_state, wait = float("inf"), None, 0
        for _ in range(epochs):
            net.train()
            order = tr[torch.randperm(len(tr), generator=g)]
            for i in range(0, len(order), self.s.batch):
                idx = order[i:i + self.s.batch]
                opt.zero_grad()
                loss = self._loss(net(X[idx]), Y[idx])
                loss.backward()
                opt.step()
            sched.step()
            net.eval()
            with torch.no_grad():
                out = net(X[val])
                # stop on the mean's error; the weighted likelihood is not comparable across epochs
                v = float(((out[:, :Y.shape[1]] - Y[val]) ** 2).mean())
            if v < best - 1e-5:
                best, wait = v, 0
                best_state = {k: t.clone() for k, t in net.state_dict().items()}
            else:
                wait += 1
                if wait >= self.s.patience:
                    break
        if best_state is not None:
            net.load_state_dict(best_state)

    # -- prediction -------------------------------------------------------------------------------
    @torch.no_grad()
    def predict(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Mean and standard deviation in target units."""
        Xn = torch.tensor((X - self.x_mu) / self.x_sd, dtype=torch.float32)
        d = len(self.y_mu)
        mus, vars_ = [], []
        for net in self.members:
            net.eval()
            out = net(Xn)
            mus.append(out[:, :d])
            vars_.append(out[:, d:].clamp(-10, 6).exp() if self.s.heteroscedastic else torch.zeros_like(out[:, :d]))
        mu = torch.stack(mus)
        var = torch.stack(vars_).mean(0) + mu.var(0, unbiased=False)
        mean = mu.mean(0).numpy() * self.y_sd + self.y_mu
        std = var.sqrt().numpy() * self.y_sd
        return mean, std
