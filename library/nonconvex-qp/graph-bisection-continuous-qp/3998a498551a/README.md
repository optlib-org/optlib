# Minimum-weight graph cut with a prescribed part size

The model chooses vertex memberships $0 \le x_{i} \le 1$ subject to $\sum_{i \in V} x_{i} = m$. Its quadratic objective minimizes weighted squared differences across edges plus a penalty for fractional memberships. A binary optimum always exists and selects exactly $m$ vertices while minimizing the total weight of edges joining them to the remaining vertices.

- Entry: `graph-bisection-continuous-qp/3998a498551a`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each instance asks for an equal split of a graph that comes from sampled vertex pairs, from random points joined within a chosen distance, or from grid or mesh rules. Edge weights are one or random integers from a range, depending on the graph family.
- Reference: Hager, Krylyuk (1999). [Graph Partitioning and Continuous Quadratic Programming](https://people.clas.ufl.edu/hager/files/SJD000500.pdf).
- Defined by: Hager and Krylyuk (1999), [Graph Partitioning and Continuous Quadratic Programming](https://people.clas.ufl.edu/hager/files/SJD000500.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `density` | data | 0.7 | 0.1–1.0 | Target fraction of unordered pairs present for fixed_density, or edge probability p for independent G(n,p). |
| `graph_family` | other | fixed_density | fixed | Task parameter fixed at its supplied value (no validated range was declared) |
| `radius` | data | 0.25 | 0.05–1.0 | Euclidean connection distance for the geometric family, in unit-square side lengths. |
| `vertex_blocks` | size | 10 | 3–80 | Number of four-vertex blocks, giving 12 through 320 vertices. For rectangular graphs it is the number of columns in a four-row grid. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 586 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `vertex_blocks=3` | 58 | 47 |
| 0.5 | `vertex_blocks=5` | 153 | 134 |
| 0.75 | `vertex_blocks=8` | 379 | 348 |
| 1 | `vertex_blocks=10` | 586 | 547 |
| 1.5 | `vertex_blocks=15` | 1,299 | 1,240 |
| 2 | `vertex_blocks=20` | 2,292 | 2,213 |
| 3 | `vertex_blocks=30` | 5,118 | 4,999 |
| 4 | `vertex_blocks=40` | 9,064 | 8,905 |
| 6 | `vertex_blocks=60` | 20,316 | 20,077 |
| 8 | `vertex_blocks=80` | 36,048 | 35,729 |
| 12 | `vertex_blocks=120` | 80,952 | 80,473 |
| 16 | `vertex_blocks=160` | 143,776 | 143,137 |
| 24 | `vertex_blocks=240` | 323,184 | 322,225 |

## Generate instances

```bash
python library/generate.py graph-bisection-continuous-qp --seeds 1-10 --out instances/
python library/generate.py graph-bisection-continuous-qp --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
