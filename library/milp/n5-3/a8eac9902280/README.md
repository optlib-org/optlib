# Capacitated multicommodity network design

Choose integer facility counts $y_{a,t}$ and continuous commodity flows $f_{a,k}$ on directed arcs to minimize total installation and routing cost. Each commodity’s demand $d_k$ must reach its destination $e_k$ from its origin $o_k$ and may split across paths. On each arc, the commodities share the installed capacity $\sum_{t \in T} u_t y_{a,t}$.

- Entry: `n5-3/a8eac9902280`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Each region has a hub on a grid and three randomly placed customers; the network links customers to their hub, joins the hubs in a tree and adds the shortest eligible cross-region links, all in both directions. Traffic pairs favor hub endpoints and cross-region trips, demands are multiples of five, and facility capacities, installation prices and per-unit routing costs are fixed.
- MIPLIB instance: [n5-3](https://miplib.zib.de/instance_details_n5-3.html)
- Defined by: Atamtürk (2002), [On capacitated network design cut–set polyhedra](https://atamturk.ieor.berkeley.edu/pubs/_published/mathprog92-3-2002.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `regions` | size | 4 | 2–32 | Number of service regions, each with one switching hub and three customer sites. This scales the network, candidate installations and number of simultaneous demands. Five regions give 20 nodes, 50 directed arcs and 47 demands. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,640 variables, and the median solve over 3 seeds takes 18.31 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `regions=2` | 440 | 172 |
| 0.75 | `regions=3` | 930 | 366 |
| 1 | `regions=4` | 1,640 | 648 |
| 1.5 | `regions=6` | 3,540 | 1,404 |
| 2 | `regions=8` | 6,240 | 2,480 |
| 3 | `regions=12` | 13,920 | 5,544 |
| 4 | `regions=16` | 24,480 | 9,760 |
| 6 | `regions=24` | 54,960 | 21,936 |
| 8 | `regions=32` | 97,280 | 38,848 |
| 12 | `regions=48` | 217,920 | 87,072 |
| 16 | `regions=64` | 387,200 | 154,752 |

## Generate instances

```bash
python library/generate.py n5-3 --seeds 1-10 --out instances/
python library/generate.py n5-3 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 1, 'medium': 1}, crosscheck agree, structural fidelity 0.9261.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
