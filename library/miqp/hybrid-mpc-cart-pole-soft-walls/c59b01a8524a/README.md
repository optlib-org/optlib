# Model predictive control of a cart-pole between two soft walls

Over $T$ stages, the controller chooses cart forces $u_{t}$ to bring the cart to rest at the track center with the pole upright. It minimizes the sum of squared state deviations $x_{t,j}^{2}$ and squared forces $u_{t}^{2}$ plus a terminal penalty weighted by $P_{j,n}$. Feasible motion obeys linearized dynamics with spring-damper reactions $w_{t,i}$ at pole-tip contact, state and force bounds, and a terminal invariant set for contact-free feedback.

- Entry: `hybrid-mpc-cart-pole-soft-walls/c59b01a8524a`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The horizon sets how many times the same cart-pole equations repeat, with both walls present at every step at the given distance, stiffness and damping. A trial starts from the specified push or from a state reached by stepping backward from a sampled terminal state under random bounded cart forces, and later updates add either no error or Gaussian noise to the predicted next state.
- Reference: Marcucci, Tedrake (2020). [Warm Start of Mixed-Integer Programs for Model Predictive Control of Hybrid Systems](https://arxiv.org/pdf/1910.08251).
- Defined by: Marcucci and Tedrake (2020), [Warm Start of Mixed-Integer Programs for Model Predictive Control of Hybrid Systems](https://arxiv.org/pdf/1910.08251). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `horizon` | size | 60 | 2–160 | Number of predicted force and contact decisions per wall in time. The benchmark comparison range is 20–60. |
| `noise_level` | data | 0 | 0–3 | Index into the ordered trial scales (0,0.001,0.003,0.01). |
| `published_push` | data | True | fixed | Start at the published push measurement when true. Otherwise construct a seeded feasible initial measurement. |
| `wall_damping` | data | 12 | 8.0–12.0 | Common wall damping in N·s/m. |
| `wall_half_distance` | difficulty | 0.45 | 0.4–0.6 | Track half-width in m. Reducing it tightens cart travel and moves both contact surfaces inward. |
| `wall_stiffness` | data | 120 | 80.0–120.0 | Common wall stiffness in N/m. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 664 variables, and the median solve over 3 seeds takes 59.37 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `horizon=8` | 92 | 1,568 |
| 0.25 | `horizon=15` | 169 | 1,708 |
| 0.5 | `horizon=30` | 334 | 2,008 |
| 0.75 | `horizon=45` | 499 | 2,308 |
| 1 | `horizon=60` | 664 | 2,608 |
| 1.5 | `horizon=90` | 994 | 3,208 |
| 2 | `horizon=120` | 1,324 | 3,808 |
| 3 | `horizon=180` | 1,984 | 5,008 |
| 4 | `horizon=240` | 2,644 | 6,208 |
| 6 | `horizon=360` | 3,964 | 8,608 |
| 8 | `horizon=480` | 5,284 | 11,008 |
| 12 | `horizon=720` | 7,924 | 15,808 |
| 16 | `horizon=960` | 10,564 | 20,608 |
| 24 | `horizon=1440` | 15,844 | 30,208 |
| 32 | `horizon=1920` | 21,124 | 39,808 |
| 48 | `horizon=2880` | 31,684 | 59,008 |
| 64 | `horizon=3840` | 42,244 | 78,208 |
| 96 | `horizon=5760` | 63,364 | 116,608 |
| 128 | `horizon=7680` | 84,484 | 155,008 |
| 192 | `horizon=11520` | 126,724 | 231,808 |
| 256 | `horizon=15360` | 168,964 | 308,608 |
| 384 | `horizon=23040` | 253,444 | 462,208 |
| 512 | `horizon=30720` | 337,924 | 615,808 |

## Generate instances

```bash
python library/generate.py hybrid-mpc-cart-pole-soft-walls --seeds 1-10 --out instances/
python library/generate.py hybrid-mpc-cart-pole-soft-walls --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
