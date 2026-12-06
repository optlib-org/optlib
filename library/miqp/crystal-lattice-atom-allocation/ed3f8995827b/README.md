# Ion placement on a periodic lattice for crystal structure prediction

Each site $p \in P$ in a cubic unit cell receives exactly one label $\ell \in L$, representing an ion or a vacancy, with $x_{p,\ell}=1$ marking the chosen label. The placement minimizes total electrostatic and Buckingham interaction energy, including interactions with periodic images, while assigning exactly $c_t$ ions of each element $t \in T$ to the cell.

- Entry: `crystal-lattice-atom-allocation/ed3f8995827b`; class: Engineering and physical sciences
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A chemical formula, a number of formula units and a cubic cell size are drawn together from a catalogue of entries that fit the grid, which fixes the count of each ion. Every element can occupy every grid site, and the energy of every site pair follows from its periodic geometry, the formal ionic charges and fixed Buckingham parameters.
- Reference: Gerolymatos, Brubaker, Schuetz, Gusev (2026). [Crystal Structure Prediction Using Graph Neural Combinatorial Optimization](https://arxiv.org/pdf/2604.23921).
- Defined by: Gerolymatos et al. (2026), [Crystal Structure Prediction Using Graph Neural Combinatorial Optimization](https://arxiv.org/pdf/2604.23921). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `site_budget` | size | 64 | 8–512 | Maximum number of candidate sites. Use the largest integer g satisfying g³≤site_budget so the cell always has a complete cubic grid. Budgets 64 and 512 reproduce the two published grid sizes. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 192 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `site_budget=8` | 24 | 10 |
| 0.25 | `site_budget=16` | 24 | 10 |
| 0.5 | `site_budget=32` | 108 | 30 |
| 0.75 | `site_budget=48` | 108 | 30 |
| 1 | `site_budget=64` | 192 | 66 |
| 1.5 | `site_budget=96` | 192 | 66 |
| 2 | `site_budget=128` | 375 | 127 |
| 3 | `site_budget=192` | 375 | 127 |
| 4 | `site_budget=256` | 648 | 218 |
| 6 | `site_budget=384` | 1,029 | 345 |
| 8 | `site_budget=512` | 2,048 | 515 |
| 12 | `site_budget=768` | 2,187 | 731 |
| 16 | `site_budget=1024` | 3,000 | 1,002 |
| 24 | `site_budget=1536` | 3,993 | 1,333 |
| 32 | `site_budget=2048` | 5,184 | 1,730 |
| 48 | `site_budget=3072` | 8,232 | 2,746 |

## Generate instances

```bash
python library/generate.py crystal-lattice-atom-allocation --seeds 1-10 --out instances/
python library/generate.py crystal-lattice-atom-allocation --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
