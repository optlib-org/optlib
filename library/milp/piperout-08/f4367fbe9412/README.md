# Pipe routing with flexibility constraints

Select directed paths for each pipe $k$ through a three-dimensional grid of open vertices $V$, from start $s_k$ to goal $g_k$. Binary variables $x_{k,u,v}$ mark traversed edges and $y_{k,v}$ mark occupied vertices, with flow conservation imposed at every vertex. The objective minimizes total edge usage while ensuring each open vertex is occupied by at most one pipe.

- Entry: `piperout-08/f4367fbe9412`; class: Engineering and physical sciences
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A given share of the cells of a three-dimensional grid, chosen at random, is blocked, and a repair step unblocks cells until the open cells form one connected graph, with an edge between each pair of neighboring open cells. Pipes join randomly chosen open boundary vertices along vertex-disjoint paths, and every edge costs one.
- MIPLIB instance: [piperout-08](https://miplib.zib.de/instance_details_piperout-08.html)
- Defined by: Belov et al. (2019), [Position Paper: From Multi-Agent Pathfinding to Pipe Routing](https://arxiv.org/pdf/1905.08412). A publication by the authors of the publication MIPLIB cites, on the same application.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `grid_size` | size | 7 | 4–200 | Length of one side of the cubic grid in cells; grid has grid_size^3 vertices. |
| `num_pipes` | size | 7 | 1–200 | Number of pipes to route. |
| `obstacle_density` | difficulty | 0.1 | 0.0–0.4 | Fraction of grid cells randomly marked as blocked obstacles. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 12,215 variables, and the median solve over 3 seeds takes 1.44 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `grid_size=4`, `num_pipes=1` | 294 | 588 |
| 0.25 | `grid_size=4`, `num_pipes=2` | 588 | 1,118 |
| 0.5 | `grid_size=4`, `num_pipes=4` | 1,176 | 2,178 |
| 0.75 | `grid_size=5`, `num_pipes=5` | 3,020 | 5,588 |
| 1 | `grid_size=7`, `num_pipes=7` | 12,145 | 22,436 |
| 1.5 | `grid_size=10`, `num_pipes=10` | 52,730 | 97,360 |
| 2 | `grid_size=14`, `num_pipes=14` | 208,250 | 384,390 |
| 3 | `grid_size=21`, `num_pipes=21` | 1,075,368 | 1,984,036 |
| 4 | `grid_size=28`, `num_pipes=28` | 3,433,276 | 6,333,113 |

## Generate instances

```bash
python library/generate.py piperout-08 --seeds 1-10 --out instances/
python library/generate.py piperout-08 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by Gurobi 11.0.1.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity 0.76.

## Provenance

- Written with the OPTLIB workflow 0.1.0.
- Added 2026-11-22.
