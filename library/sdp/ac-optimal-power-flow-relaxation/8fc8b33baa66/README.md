# Semidefinite relaxation of alternating current optimal power flow

The relaxation chooses real generation $p_{g}$, reactive generation $q_{g}$ and a positive semidefinite matrix of voltage products with entries $W_{i,j}$ to minimize total hourly fuel cost. Real and reactive power must balance at each bus $k \in N$, subject to generator output and voltage magnitude limits. Apparent power at each end of a rated branch $\ell \in H$ must satisfy $|F_{\ell,e}| \le R_{\ell}$.

- Entry: `ac-optimal-power-flow-relaxation/8fc8b33baa66`; class: Energy and utilities
- Level: Scenario. Instances are built from a simulated application, following its rules. Generator buses sit on a grid, load buses are placed at random around them, and the shortest eligible links add loops to a connected network. Line lengths give most electrical properties, power flows at the generated bus voltages give loads and generator limits, and random fuel prices and heat-use coefficients give generation costs.
- Reference: Andersen, Hansson, Vandenberghe (2013). [Reduced-Complexity Semidefinite Relaxations of Optimal Power Flow Problems](https://arxiv.org/pdf/1308.6718).
- Defined by: Andersen et al. (2013), [Reduced-Complexity Semidefinite Relaxations of Optimal Power Flow Problems](https://arxiv.org/pdf/1308.6718). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_buses` | size | 52 | 12–416 | Number of physical buses. Generator count, load districts and branch count scale with it. |
| `tight_terminal_rating` | difficulty | False | fixed | Tighten the radial load circuit's rating to its receiving-end MVA, retaining both terminal cones. False reproduces the IEEE cases' empty screened set. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 5,604 variables, and the median solve over 3 seeds takes 10.52 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_buses=12` | 330 | 207 |
| 0.25 | `num_buses=13` | 387 | 239 |
| 0.5 | `num_buses=26` | 1,450 | 816 |
| 0.75 | `num_buses=39` | 3,189 | 1,731 |
| 1 | `num_buses=52` | 5,604 | 2,984 |
| 1.5 | `num_buses=78` | 12,462 | 6,504 |
| 2 | `num_buses=104` | 22,024 | 11,376 |
| 3 | `num_buses=156` | 49,254 | 25,173 |
| 4 | `num_buses=208` | 87,306 | 44,381 |
| 6 | `num_buses=312` | 195,858 | 99,021 |
| 8 | `num_buses=416` | 347,668 | 175,290 |
| 12 | `num_buses=624` | 781,092 | 392,730 |

## Generate instances

```bash
python library/generate.py ac-optimal-power-flow-relaxation --seeds 1-10 --out instances/
python library/generate.py ac-optimal-power-flow-relaxation --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
