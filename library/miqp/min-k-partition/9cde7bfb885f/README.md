# Minimum weight graph partition with a bounded number of parts

Choose binary assignments $x_{i,p}$ so that each vertex $i \in V$ belongs to exactly one part $p \in P$, allowing parts to be empty. Minimize the sum of weights $w_{i,j}$ over edges $(i,j) \in E$ whose endpoints belong to the same part.

- Entry: `min-k-partition/9cde7bfb885f`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The vertices are numbered consecutively, and every pair is joined by an edge whose weight is the difference of the two labels. The vertex count and the maximum number of parts are parameters, and nothing is random.
- Reference: Ghaddar, Anjos, Liers (2011). [A Branch-and-Cut Algorithm based on Semidefinite Programming for the Minimum k-Partition Problem](https://kups.ub.uni-koeln.de/54913/1/zaik2007-557.pdf).
- Defined by: Ghaddar et al. (2011), [A Branch-and-Cut Algorithm based on Semidefinite Programming for the Minimum k-Partition Problem](https://kups.ub.uni-koeln.de/54913/1/zaik2007-557.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `max_parts` | difficulty | 4 | 2–4 | Maximum number of nonempty parts. Increasing k allows finer partitions and gives each vertex another assignment choice. |
| `num_vertices` | size | 18 | 4–320 | Number of labeled vertices in the Clique instance. Each additional vertex joins every earlier vertex by one edge. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 72 variables, and the median solve over 3 seeds takes 11.54 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=4` | 16 | 4 |
| 0.5 | `num_vertices=9` | 36 | 9 |
| 0.75 | `num_vertices=14` | 56 | 14 |
| 1 | `num_vertices=18` | 72 | 18 |
| 1.5 | `num_vertices=27` | 108 | 27 |
| 2 | `num_vertices=36` | 144 | 36 |
| 3 | `num_vertices=54` | 216 | 54 |
| 4 | `num_vertices=72` | 288 | 72 |
| 6 | `num_vertices=108` | 432 | 108 |
| 8 | `num_vertices=144` | 576 | 144 |
| 12 | `num_vertices=216` | 864 | 216 |
| 16 | `num_vertices=288` | 1,152 | 288 |
| 24 | `num_vertices=432` | 1,728 | 432 |
| 32 | `num_vertices=576` | 2,304 | 576 |
| 48 | `num_vertices=864` | 3,456 | 864 |
| 64 | `num_vertices=1152` | 4,608 | 1,152 |
| 96 | `num_vertices=1728` | 6,912 | 1,728 |
| 128 | `num_vertices=2304` | 9,216 | 2,304 |

## Generate instances

```bash
python library/generate.py min-k-partition --seeds 1-10 --out instances/
python library/generate.py min-k-partition --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
