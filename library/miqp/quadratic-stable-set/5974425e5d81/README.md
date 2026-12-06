# Quadratic stable set

Choose vertices from $V$, with $x_{i}=1$ if vertex $i$ is selected and $x_{i}=0$ otherwise. Minimize the sum of the cost $c_{i}$ for each selected vertex and the cost $q_{i,j}$ for each pair $(i,j)\in U$ whose vertices are both selected. At most one endpoint of each edge $(i,j)\in E$ may be selected.

- Entry: `quadratic-stable-set/5974425e5d81`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The graph is drawn by sampling distinct vertex pairs uniformly until it has the edge count the requested density sets. Every vertex and every unordered vertex pair has a uniform integer cost from 1 to 100, and a random selection of costs, as close to the requested percentage as possible, is made negative.
- Reference: Furini, Traversi (2013). [Hybrid LP/SDP Bounding Procedure](https://optimization-online.org/wp-content/uploads/2012/10/3652.pdf). Lecture Notes in Computer Science Experimental Algorithms, 248–259.
- Defined by: Furini and Traversi, [Hybrid LP/SDP Bounding Procedure](https://optimization-online.org/wp-content/uploads/2012/10/3652.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `edge_density_percent` | difficulty | 25 | 25–75 | Percentage of unordered pairs made edges, rounded down to a whole edge count. Higher density imposes more exclusions. |
| `n` | size | 48 | 8–800 | Number of graph vertices. |
| `negative_cost_percent` | data | 75 | 25–75 | Percentage of costs made negative in the minimization objective. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 48 variables, and the median solve over 3 seeds takes 45.88 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=8` | 8 | 7 |
| 0.25 | `n=12` | 12 | 16 |
| 0.5 | `n=24` | 24 | 69 |
| 0.75 | `n=36` | 36 | 157 |
| 1 | `n=48` | 48 | 282 |
| 1.5 | `n=72` | 72 | 639 |
| 2 | `n=96` | 96 | 1,140 |
| 3 | `n=144` | 144 | 2,574 |
| 4 | `n=192` | 192 | 4,584 |
| 6 | `n=288` | 288 | 10,332 |
| 8 | `n=384` | 384 | 18,384 |
| 12 | `n=576` | 576 | 41,400 |
| 16 | `n=768` | 768 | 73,632 |
| 24 | `n=1152` | 1,152 | 165,744 |
| 32 | `n=1536` | 1,536 | 294,720 |
| 48 | `n=2304` | 2,304 | 663,264 |
| 64 | `n=3072` | 3,072 | 1,179,264 |
| 96 | `n=4608` | 4,608 | 2,653,632 |

## Generate instances

```bash
python library/generate.py quadratic-stable-set --seeds 1-10 --out instances/
python library/generate.py quadratic-stable-set --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
