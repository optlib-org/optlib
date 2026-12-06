# Two-layer bipartite crossing minimization

On each of two parallel lines, the binary variable $x_{\ell,i,j}$ records whether vertex $i$ precedes vertex $j$ on layer $\ell$, and transitivity constraints enforce a consistent order on each line. The objective minimizes the number of pairs of straight edges in $E$ whose endpoints appear in opposite orders on the two lines.

- Entry: `bipartite-crossing-minimization/4950e0c8464e`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each graph has two layers of equal size, and the chosen density fixes the number of edges, drawn as that many distinct pairs uniformly at random with one vertex on each layer.
- Reference: Buchheim, Wiegele, Zheng (2010). [Exact Algorithms for the Quadratic Linear Ordering Problem](https://kups.ub.uni-koeln.de/54924/1/zaik2007-560.pdf).
- Defined by: Buchheim et al. (2010), [Exact Algorithms for the Quadratic Linear Ordering Problem](https://kups.ub.uni-koeln.de/54924/1/zaik2007-560.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `density_slot` | data | 8 | 0–17 | Selects a density from the published menu for the layer size. For n <= 16, successive pairs of slots select 10, 20, ..., 90 percent. For n > 16, slots 0 through 8 select 10 percent and slots 9 through 17 select 20 percent. |
| `size_step` | size | 0 | 0–32 | Number of two-vertex increments above ten vertices per layer. Steps 0 through 7 reproduce all reported layer sizes. Step 0 gives 90 binaries and 480 rows. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 90 variables, and the median solve over 3 seeds takes 23.44 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 |  | 90 | 480 |

## Generate instances

```bash
python library/generate.py bipartite-crossing-minimization --seeds 1-10 --out instances/
python library/generate.py bipartite-crossing-minimization --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
