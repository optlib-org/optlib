# Lovász theta number of a graph

Choose a symmetric positive semidefinite matrix with entries $X_{i,j}$ indexed by vertices $i,j \in V$ to maximize the sum of all its entries. The trace must satisfy $\sum_{i \in V} X_{i,i} = 1$, and every edge $(i,j) \in E$ requires $X_{i,j} = 0$.

- Entry: `lovasz-theta/06783f267173`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The vertices are labeled consecutively, and the edge count is half the number of vertices times the target mean degree, rounded down; the edges are that many distinct unordered vertex pairs sampled uniformly.
- Reference: Knuth (1993). [The Sandwich Theorem](https://arxiv.org/pdf/math/9312214).
- Defined by: Knuth (1993), [The Sandwich Theorem](https://arxiv.org/pdf/math/9312214). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_vertices` | size | 248 | 32–2400 | Number of vertices in the synthetic graph and order of the PSD matrix. |
| `target_mean_degree` | difficulty | 30 | 2–30 | Controls how many vertex pairs must be orthogonal. For n vertices and target d, the graph has floor(nd/2) edges. Increasing d at fixed n adds edge equalities. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 30,876 variables, and the median solve over 3 seeds takes 13.44 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=32` | 528 | 481 |
| 0.25 | `num_vertices=62` | 1,953 | 931 |
| 0.5 | `num_vertices=124` | 7,750 | 1,861 |
| 0.75 | `num_vertices=186` | 17,391 | 2,791 |
| 1 | `num_vertices=248` | 30,876 | 3,721 |
| 1.5 | `num_vertices=372` | 69,378 | 5,581 |
| 2 | `num_vertices=496` | 123,256 | 7,441 |
| 3 | `num_vertices=744` | 277,140 | 11,161 |
| 4 | `num_vertices=992` | 492,528 | 14,881 |
| 6 | `num_vertices=1488` | 1,107,816 | 22,321 |
| 8 | `num_vertices=1984` | 1,969,120 | 29,761 |
| 12 | `num_vertices=2976` | 4,429,776 | 44,641 |

## Generate instances

```bash
python library/generate.py lovasz-theta --seeds 1-10 --out instances/
python library/generate.py lovasz-theta --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
