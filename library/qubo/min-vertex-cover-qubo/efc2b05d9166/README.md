# Minimum weight vertex cover

For each vertex $i \in V$, choose $x_i \in \{0,1\}$, where $x_i=1$ selects the vertex. Minimize the total selected weight $\sum_{i \in V} w_i x_i$ plus a penalty $P$ for each edge $(i,j) \in E$ with neither endpoint selected. Because $P>w_i$ for every $i \in V$, every optimum covers every edge.

- Entry: `min-vertex-cover-qubo/efc2b05d9166`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The graph either joins each pair of vertices independently with the same probability or places vertices uniformly in the unit square and joins pairs within the chosen radius. Vertex weights are all one or uniform integers from one to the chosen maximum, and the penalty for an uncovered edge is one more than the largest weight.
- Reference: Glover, Kochenberger, Du (2019). [Quantum Bridge Analytics I: A Tutorial on Formulating and Using QUBO Models](https://arxiv.org/pdf/1811.11538).
- Defined by: Glover et al. (2019), [Quantum Bridge Analytics I: A Tutorial on Formulating and Using QUBO Models](https://arxiv.org/pdf/1811.11538). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `edge_probability` | difficulty | 0.155 | 0.01–0.5 | Probability of including each unordered vertex pair in G(n,p). Increasing it raises the expected number of edges to cover. Applies only when geometric is false. |
| `geometric` | data | False | fixed | True selects a random geometric graph in the unit square. False selects G(n,p). |
| `num_vertices` | size | 104 | 1–1280 | Number of vertices in the graph. |
| `radius` | difficulty | 0.18 | 0.02–0.5 | Maximum Euclidean distance for a geometric edge, in unit-square length units. Increasing it adds coverage requirements for a fixed point set. Applies only when geometric is true. |
| `weight_max` | data | 1 | 1–100 | Inclusive upper bound on the discrete uniform vertex weight. A value of 1 gives unit weights. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 104 variables, and the median solve over 3 seeds takes 31.31 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=13` | 13 | 0 |
| 0.25 | `num_vertices=26` | 26 | 0 |
| 0.5 | `num_vertices=52` | 52 | 0 |
| 0.75 | `num_vertices=78` | 78 | 0 |
| 1 | `num_vertices=104` | 104 | 0 |
| 1.5 | `num_vertices=156` | 156 | 0 |
| 2 | `num_vertices=208` | 208 | 0 |
| 3 | `num_vertices=312` | 312 | 0 |
| 4 | `num_vertices=416` | 416 | 0 |
| 6 | `num_vertices=624` | 624 | 0 |
| 8 | `num_vertices=832` | 832 | 0 |
| 12 | `num_vertices=1248` | 1,248 | 0 |
| 16 | `num_vertices=1664` | 1,664 | 0 |
| 24 | `num_vertices=2496` | 2,496 | 0 |
| 32 | `num_vertices=3328` | 3,328 | 0 |
| 48 | `num_vertices=4992` | 4,992 | 0 |
| 64 | `num_vertices=6656` | 6,656 | 0 |
| 96 | `num_vertices=9984` | 9,984 | 0 |

## Generate instances

```bash
python library/generate.py min-vertex-cover-qubo --seeds 1-10 --out instances/
python library/generate.py min-vertex-cover-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
