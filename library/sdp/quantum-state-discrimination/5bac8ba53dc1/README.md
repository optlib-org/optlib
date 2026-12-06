# Minimum-error quantum state discrimination

For each possible state $i \in I$, choose a measurement operator represented by $P_{i}$ to maximize the probability of correct identification, weighted by the prior probabilities $p_{i}$. Each $P_{i}$ must represent a positive semidefinite Hermitian operator, and the operators must sum to the identity.

- Entry: `quantum-state-discrimination/5bac8ba53dc1`; class: Engineering and physical sciences
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each random state is a complex Gaussian vector, for a pure state, or a square complex Gaussian matrix, for a mixed state, multiplied by its conjugate transpose and normalized to trace one. The priors are random weights uniform from 1 to 6, normalized, except in the two-dimensional example with three pure states, where the states and their priors are fixed.
- Reference: Eldar, Megretski, Verghese (2002). [Designing Optimal Quantum Detectors Via Semidefinite Programming](https://arxiv.org/pdf/quant-ph/0205178).
- Defined by: Eldar et al. (2002), [Designing Optimal Quantum Detectors Via Semidefinite Programming](https://arxiv.org/pdf/quant-ph/0205178). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `alternative_states` | size | 2 | 1–19 | Number of preparation alternatives in addition to the first state, giving m=1+alternative_states. Values 2 through 19 cover the requested 3 through 20 states. Value 1 permits a smaller two-state instance. |
| `density_coordinate_budget` | size | 1444 | 4–4096 | Real-coordinate budget for one Hermitian density matrix before imposing unit trace. Use n=floor(sqrt(budget)), since an n by n Hermitian matrix has n² real coordinates. Budget n² selects dimension n exactly. Budgets 64 through 4096 cover the requested synthetic dimensions 8 through 64. |
| `pure_states` | data | False | fixed | Selects one-column pure preparations when true and square Gaussian factors for synthetic mixed states when false. The pure case at n=2 and m=3 reproduces Section 5.1 exactly. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 8,778 variables, and the median solve over 3 seeds takes 13.04 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `alternative_states=1`, `density_coordinate_budget=180` | 702 | 533 |
| 0.25 | `alternative_states=1`, `density_coordinate_budget=361` | 1,482 | 1,121 |
| 0.5 | `alternative_states=1`, `density_coordinate_budget=722` | 2,756 | 2,080 |
| 0.75 | `alternative_states=2`, `density_coordinate_budget=1083` | 6,240 | 4,192 |
| 1 | `alternative_states=2`, `density_coordinate_budget=1444` | 8,778 | 5,890 |
| 1.5 | `alternative_states=3`, `density_coordinate_budget=2166` | 17,112 | 10,764 |
| 2 | `alternative_states=4`, `density_coordinate_budget=2888` | 28,355 | 17,119 |
| 3 | `alternative_states=6`, `density_coordinate_budget=4332` | 59,605 | 34,255 |
| 4 | `alternative_states=8`, `density_coordinate_budget=5776` | 104,652 | 58,444 |
| 6 | `alternative_states=12`, `density_coordinate_budget=8664` | 226,083 | 122,295 |
| 8 | `alternative_states=16`, `density_coordinate_budget=11552` | 391,085 | 207,901 |

## Generate instances

```bash
python library/generate.py quantum-state-discrimination --seeds 1-10 --out instances/
python library/generate.py quantum-state-discrimination --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
