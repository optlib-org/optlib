# Disjoint bilinear programming

Choose a point with nonnegative coordinates $x_i$ and another with nonnegative coordinates $y_j$, each from a bounded polytope defined by its own linear inequalities. Minimize the sum of the linear costs $\sum_{i\in I} c_i x_i$ and $\sum_{j\in J} d_j y_j$ and the bilinear interaction cost $\sum_{i\in I}\sum_{j\in J} q_{i,j} x_i y_j$.

- Entry: `disjoint-bilinear-program/a583a48c2401`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each polytope has the requested numbers of coordinates and inequalities, with uniform integer coefficients from 1 to 16 and right-hand sides drawn uniformly from 12 to 20. All linear and bilinear objective coefficients are uniform on a symmetric grid between −1 and 1.
- Reference: Konno (1975). [A Cutting Plane Algorithm for Solving Bilinear Programs](https://pure.iiasa.ac.at/id/eprint/455/1/RM-75-061.pdf).
- Defined by: Konno (1975), [A Cutting Plane Algorithm for Solving Bilinear Programs](https://pure.iiasa.ac.at/id/eprint/455/1/RM-75-061.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `m_x` | size | 24 | 1–128 | Number of inequality rows defining the first polytope. |
| `m_y` | size | 24 | 1–128 | Number of inequality rows defining the second polytope. |
| `n_x` | size | 34 | 1–256 | Number of coordinates in the first polytope. |
| `n_y` | size | 34 | 1–256 | Number of coordinates in the second polytope. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 68 variables, and the median solve over 3 seeds takes 11.33 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `m_x=3`, `m_y=3`, `n_x=4`, `n_y=4` | 8 | 6 |
| 0.25 | `m_x=6`, `m_y=6`, `n_x=8`, `n_y=8` | 16 | 12 |
| 0.5 | `m_x=12`, `m_y=12`, `n_x=17`, `n_y=17` | 34 | 24 |
| 0.75 | `m_x=18`, `m_y=18`, `n_x=26`, `n_y=26` | 52 | 36 |
| 1 | `m_x=24`, `m_y=24`, `n_x=34`, `n_y=34` | 68 | 48 |
| 1.5 | `m_x=36`, `m_y=36`, `n_x=51`, `n_y=51` | 102 | 72 |
| 2 | `m_x=48`, `m_y=48`, `n_x=68`, `n_y=68` | 136 | 96 |
| 3 | `m_x=72`, `m_y=72`, `n_x=102`, `n_y=102` | 204 | 144 |
| 4 | `m_x=96`, `m_y=96`, `n_x=136`, `n_y=136` | 272 | 192 |
| 6 | `m_x=144`, `m_y=144`, `n_x=204`, `n_y=204` | 408 | 288 |
| 8 | `m_x=192`, `m_y=192`, `n_x=272`, `n_y=272` | 544 | 384 |
| 12 | `m_x=288`, `m_y=288`, `n_x=408`, `n_y=408` | 816 | 576 |
| 16 | `m_x=384`, `m_y=384`, `n_x=544`, `n_y=544` | 1,088 | 768 |
| 24 | `m_x=576`, `m_y=576`, `n_x=816`, `n_y=816` | 1,632 | 1,152 |
| 32 | `m_x=768`, `m_y=768`, `n_x=1088`, `n_y=1088` | 2,176 | 1,536 |
| 48 | `m_x=1152`, `m_y=1152`, `n_x=1632`, `n_y=1632` | 3,264 | 2,304 |
| 64 | `m_x=1536`, `m_y=1536`, `n_x=2176`, `n_y=2176` | 4,352 | 3,072 |

## Generate instances

```bash
python library/generate.py disjoint-bilinear-program --seeds 1-10 --out instances/
python library/generate.py disjoint-bilinear-program --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
