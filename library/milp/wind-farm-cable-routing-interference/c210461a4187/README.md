# Wind farm turbine placement and cable routing with wake losses

Choose turbine sites with $y_{i}$ and cable arcs with $x_{u,v}$ to form a tree connecting the installed turbines to substation $r$ while minimizing total cable cost $\sum_{(u,v)\in A} c_{u,v}x_{u,v}$ plus turbine and foundation cost $\sum_{(u,v)\in A} b_v x_{u,v}$. Installed turbines must be at least $D$ apart, and gross annual production $\sum_{i\in P} q_i y_i$ must reach quota $Q$ after deducting pairwise wake losses in both directions.

- Entry: `wind-farm-cable-routing-interference/c210461a4187`; class: Energy and utilities
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator picks one of three generated offshore surveys at random, samples turbine sites that pass a layout check and places the substation at the mean position of the whole survey. Distances give spacing conflicts, cable availability and cable costs, water depths give installation costs, and wind speeds, directions and frequencies give annual production and the wake losses between sites.
- Reference: Pedersen, Lindner, Rehfeldt, Koch (2025). [Integrated Wind Farm Design: Optimizing Turbine Placement and Cable Routing with Wake Effects](https://arxiv.org/pdf/2501.07203).
- Defined by: Pedersen et al. (2025), [Integrated Wind Farm Design: Optimizing Turbine Placement and Cable Routing with Wake Effects](https://arxiv.org/pdf/2501.07203). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_sites` | size | 52 | 18–500 | Number of candidate turbine locations sampled from the offshore survey. |
| `quota_rank` | difficulty | 0.25 | 0.0–1.0 | Selects an increasing quota from the eligible area-and-size menu. For k levels use zero-based index floor(quota_rank·(k−1)+0.5). |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,672 variables, and the median solve over 3 seeds takes 11.83 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_sites=18` | 355 | 493 |
| 0.5 | `num_sites=26` | 685 | 961 |
| 0.75 | `num_sites=39` | 1,510 | 2,166 |
| 1 | `num_sites=52` | 2,662 | 3,863 |
| 1.5 | `num_sites=78` | 6,045 | 8,920 |
| 2 | `num_sites=104` | 10,694 | 15,867 |
| 3 | `num_sites=156` | 23,358 | 34,537 |
| 4 | `num_sites=208` | 41,178 | 60,917 |
| 6 | `num_sites=312` | 92,300 | 136,782 |
| 8 | `num_sites=416` | 164,654 | 244,669 |
| 12 | `num_sites=624` | 370,566 | 551,597 |

## Generate instances

```bash
python library/generate.py wind-farm-cable-routing-interference --seeds 1-10 --out instances/
python library/generate.py wind-farm-cable-routing-interference --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
