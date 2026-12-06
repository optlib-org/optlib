# State-task network scheduling for multipurpose batch plants

Choose batch starts $x_{i,j,t}$ on eligible task and unit pairs $(i,j) \in E$ and size each batch within $\underline{b}_{i,j} \le b_{i,j,t} \le \bar{b}_{i,j}$. Maximize the final product stock value $\sum_{k \in K} v_{k} s_{k,H}$ minus the cost $c_{i,j}$ of each start. Batches must finish by $H$ without overlapping in any unit, while material stocks $s_{k,t}$ satisfy flow balances and storage bounds $\underline{s}_{k} \le s_{k,t} \le \bar{s}_{k}$.

- Entry: `state-task-network-batch-scheduling/dec0ccb3d6b3`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Every instance uses the Kondili recipes, with tasks matched to the mixer, reactors and separator by equipment type. Each additional reactor has a random capacity from 50 to 80 units, which is its batch limit and sets its reaction times and start costs by interpolation between the two reference reactors. Physical times are rounded up to whole intervals on a grid set by a parameter or by the seed.
- Reference: Liñán, Stinchfield, Laird, Kronqvist (2026). [Set-based Formulations for the State Task Network Scheduling Problem](https://psecommunity.org/wp-content/plugins/wpor/includes/file/2606/LAPSE-2026.0479-1v1.pdf).
- Defined by: Liñán et al. (2026), [Set-based Formulations for the State Task Network Scheduling Problem](https://psecommunity.org/wp-content/plugins/wpor/includes/file/2606/LAPSE-2026.0479-1v1.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `grid_id` | data | 10 | 0–20 | IDs 1–20 select the corresponding Table B6 discretization. Zero selects a seeded draw from IDs 16–19, giving 25, 31, 41, or 61 grid points. |
| `reactor_count` | size | 3 | 1–16 | Number of physical reactors competing for the same feeds and intermediate tanks. Two reproduces Appendix B equipment. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 341 variables, and the median solve over 3 seeds takes 62.68 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `reactor_count=1` | 209 | 242 |
| 0.5 | `reactor_count=2` | 275 | 319 |
| 1 | `reactor_count=3` | 341 | 396 |
| 1.5 | `reactor_count=4` | 407 | 473 |
| 2 | `reactor_count=6` | 539 | 627 |
| 3 | `reactor_count=9` | 737 | 858 |
| 4 | `reactor_count=12` | 935 | 1,089 |
| 6 | `reactor_count=18` | 1,331 | 1,551 |
| 8 | `reactor_count=24` | 1,727 | 2,013 |
| 12 | `reactor_count=36` | 2,519 | 2,937 |
| 16 | `reactor_count=48` | 3,311 | 3,861 |
| 24 | `reactor_count=72` | 4,895 | 5,709 |
| 32 | `reactor_count=96` | 6,479 | 7,557 |
| 48 | `reactor_count=144` | 9,647 | 11,253 |
| 64 | `reactor_count=192` | 12,815 | 14,949 |
| 96 | `reactor_count=288` | 19,151 | 22,341 |
| 128 | `reactor_count=384` | 25,487 | 29,733 |
| 192 | `reactor_count=576` | 38,159 | 44,517 |
| 256 | `reactor_count=768` | 50,831 | 59,301 |
| 384 | `reactor_count=1152` | 76,175 | 88,869 |
| 512 | `reactor_count=1536` | 101,519 | 118,437 |
| 768 | `reactor_count=2304` | 152,207 | 177,573 |
| 1024 | `reactor_count=3072` | 202,895 | 236,709 |

## Generate instances

```bash
python library/generate.py state-task-network-batch-scheduling --seeds 1-10 --out instances/
python library/generate.py state-task-network-batch-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
