# Maximum independent set

In an undirected graph with vertex set $V$ and edge set $E$, the binary variable $x_{v}$ records whether vertex $v$ is selected. Maximize the number of selected vertices $\sum_{v \in V} x_{v}$, subject to $x_{u} + x_{v} \le 1$ for every edge $(u,v) \in E$ so that no two selected vertices are adjacent.

- Entry: `sorrell3/262941f344c9`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The graph has the given number of vertices, and each pair is joined independently with the chosen probability of 20%, 50% or 70%. Each edge keeps its two endpoints from being selected together.
- MIPLIB instance: [sorrell3](https://miplib.zib.de/instance_details_sorrell3.html)
- Defined by: Xu et al. (2025), [QAOA Parameter Transferability for Maximum Independent Set using Graph Attention Networks](https://arxiv.org/pdf/2504.21135). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `density_setting` | difficulty | 1 | 0–2 | Index of the paper's edge-probability setting. Values 0, 1 and 2 select 0.2, 0.5 and 0.7, respectively. Higher settings increase the expected number of conflicting pairs. |
| `num_vertices` | size | 112 | 12–1792 | Number of vertices in the generated graph. The range includes the paper's scaling experiment and the 1,024-vertex reference size. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 112 variables, and the median solve over 3 seeds takes 10.55 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=14` | 14 | 41 |
| 0.25 | `num_vertices=28` | 28 | 188 |
| 0.5 | `num_vertices=56` | 56 | 747 |
| 0.75 | `num_vertices=84` | 84 | 1,721 |
| 1 | `num_vertices=112` | 112 | 3,093 |
| 1.5 | `num_vertices=168` | 168 | 7,027 |
| 2 | `num_vertices=224` | 224 | 12,508 |
| 3 | `num_vertices=336` | 336 | 28,123 |
| 4 | `num_vertices=448` | 448 | 50,028 |
| 6 | `num_vertices=672` | 672 | 112,745 |
| 8 | `num_vertices=896` | 896 | 200,288 |
| 12 | `num_vertices=1344` | 1,344 | 450,819 |
| 16 | `num_vertices=1792` | 1,792 | 802,157 |
| 24 | `num_vertices=2688` | 2,688 | 1,804,751 |
| 32 | `num_vertices=3584` | 3,584 | 3,210,762 |
| 48 | `num_vertices=5376` | 5,376 | 7,222,692 |
| 64 | `num_vertices=7168` | 7,168 | 12,840,942 |

## Generate instances

```bash
python library/generate.py sorrell3 --seeds 1-10 --out instances/
python library/generate.py sorrell3 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.945.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
