# Optimal experimental design for ternary liquid-liquid equilibria

Choose the share of experimental effort $w_{i}$ for each candidate mixture $i \in I$ that separates into two liquid phases, subject to $w_{i} \ge 0$ and $\sum_{i \in I} w_{i} = 1$. Using composition measurements from both phases, the design either minimizes the sum of the estimation variances for the binary interaction parameters or maximizes information in the least informative parameter direction.

- Entry: `liquid-liquid-equilibria-experiment-design/931b7a390a9a`; class: Statistics, finance and machine learning
- Level: Scenario. Instances are built from a simulated application, following its rules. For the chosen liquid system, fixed interaction parameters decide which mixtures on an evenly spaced composition grid split into two liquid phases. Each experiment's information comes from how two component fractions in each phase respond to changes in those parameters, and nothing is random.
- Reference: Duarte, Atkinson, Granjo, Oliveira (2019). [Optimal Design of Experiments for Liquid–Liquid Equilibria Characterization via Semidefinite Programming](https://eprints.lse.ac.uk/102500/1/Optimal.pdf).
- Defined by: Duarte et al. (2019), [Optimal Design of Experiments for Liquid–Liquid Equilibria Characterization via Semidefinite Programming](https://eprints.lse.ac.uk/102500/1/Optimal.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `criterion` | other | A | fixed | Task parameter fixed at its supplied value (no validated range was declared) |
| `example` | data | 3 | 1–3 | Paper example selecting the chemical system, nominal parameters and estimated coordinates. |
| `grid_subdivisions` | size | 100 | 6–200 | Number m of equal intervals per composition axis. Values 10 and 50 give the requested 66- and 1,326-feed grids. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,774 variables, and the median solve over 3 seeds takes 10.62 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `grid_subdivisions=12` | 465 | 352 |
| 0.25 | `grid_subdivisions=25` | 684 | 352 |
| 0.5 | `grid_subdivisions=50` | 1,510 | 352 |
| 0.75 | `grid_subdivisions=75` | 2,873 | 352 |
| 1 | `grid_subdivisions=100` | 4,774 | 352 |
| 1.5 | `grid_subdivisions=150` | 10,182 | 352 |
| 2 | `grid_subdivisions=200` | 17,732 | 352 |
| 3 | `grid_subdivisions=300` | 39,274 | 352 |

## Generate instances

```bash
python library/generate.py liquid-liquid-equilibria-experiment-design --seeds 1-10 --out instances/
python library/generate.py liquid-liquid-equilibria-experiment-design --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
