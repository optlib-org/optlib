# Ising spin glass ground state on a toroidal grid

Choose a spin label $x_{i} \in \{0,1\}$ for each site $i \in I$ on a square grid that wraps around in both directions. Maximize the sum of signed weights $w_{e}$ over nearest-neighbor bonds $e \in E$ whose endpoints have different labels. Every binary labeling is feasible.

- Entry: `ising-spin-glass-torus/de4db7a93ca9`; class: Engineering and physical sciences
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The grid size fixes the sites and bonds: each site connects to its right and lower neighbours, wrapping around the edges, and each bond has an independent Gaussian weight with mean zero and variance one.
- Reference: Wiegele (2007). [Biq Mac Library - A collection of Max-Cut and quadratic 0-1 programming instances of medium size](https://biqmac.aau.at/biqmaclib.pdf).
- Defined by: Wiegele (2007), [Biq Mac Library - A collection of Max-Cut and quadratic 0-1 programming instances of medium size](https://biqmac.aau.at/biqmaclib.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `side_length` | size | 27 | 3–160 | Sites per side. The minimum gives four distinct neighbours per site and nine sites overall. The maximum gives 25,600 sites and 51,200 undirected bonds. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 729 variables, and the median solve over 3 seeds takes 16.61 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `side_length=3` | 9 | 0 |
| 0.25 | `side_length=7` | 49 | 0 |
| 0.5 | `side_length=14` | 196 | 0 |
| 0.75 | `side_length=20` | 400 | 0 |
| 1 | `side_length=27` | 729 | 0 |
| 1.5 | `side_length=40` | 1,600 | 0 |
| 2 | `side_length=54` | 2,916 | 0 |
| 3 | `side_length=81` | 6,561 | 0 |
| 4 | `side_length=108` | 11,664 | 0 |
| 6 | `side_length=162` | 26,244 | 0 |
| 8 | `side_length=216` | 46,656 | 0 |
| 12 | `side_length=324` | 104,976 | 0 |
| 16 | `side_length=432` | 186,624 | 0 |
| 24 | `side_length=648` | 419,904 | 0 |

## Generate instances

```bash
python library/generate.py ising-spin-glass-torus --seeds 1-10 --out instances/
python library/generate.py ising-spin-glass-torus --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
