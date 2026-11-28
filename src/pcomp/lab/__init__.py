"""The simulated world: hidden truth for the lab, the data stream and the evaluation.

Only this package reads config/lab/. Product code (physics, surrogate, design, assist, data, api)
never imports it; tests check that."""
