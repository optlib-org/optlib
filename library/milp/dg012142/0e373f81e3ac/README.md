# Capacitated multilevel lot sizing with overtime

Choose setups $y_{i,t}$, lot sizes $x_{i,t}$, closing inventories $s_{i,t}$ and overtime $o_{k,t}$ to minimize setup, holding and overtime costs. Each lot requires a setup, finished-product demand $d_{i,t}$ must be met on time, and each unit of an assembly consumes $r_{i,j}$ units of a component in the same period. Processing and setup time together cannot exceed regular capacity plus overtime $C_{k}+o_{k,t}$.

- Entry: `dg012142/0e373f81e3ac`; class: Production, supply chain and natural resources
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator builds production cells with a machine for each stage and randomly links parts to modules and modules to finished products, sometimes sharing components between assemblies. Sampled item attributes give processing times and costs, seasonal orders fluctuate at random, and the production needed to fill those orders sets the opening stocks and regular machine capacities.
- MIPLIB instance: [dg012142](https://miplib.zib.de/instance_details_dg012142.html)
- Defined by: Akartunalı and Miller (2007), [A Heuristic Approach for Big Bucket Multi-Level Production Planning Problems](https://strathprints.strath.ac.uk/18806/6/strathprints018806.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_items` | size | 40 | 8–320 | Manufactured catalog size. Larger catalogs add production cells, machines and component-sharing relationships. |
| `regular_time_ratio` | difficulty | 0.95 | 0.75–1.25 | Regular capacity as a share of mean lot-for-lot machine load. Lower values tighten the regular-time budget. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,016 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_items=8` | 432 | 304 |
| 0.25 | `num_items=10` | 528 | 368 |
| 0.5 | `num_items=20` | 1,008 | 688 |
| 0.75 | `num_items=30` | 1,536 | 1,056 |
| 1 | `num_items=40` | 2,016 | 1,376 |
| 1.5 | `num_items=60` | 3,024 | 2,064 |
| 2 | `num_items=80` | 4,032 | 2,752 |
| 3 | `num_items=120` | 6,048 | 4,128 |
| 4 | `num_items=160` | 8,064 | 5,504 |
| 6 | `num_items=240` | 12,096 | 8,256 |
| 8 | `num_items=320` | 16,128 | 11,008 |
| 12 | `num_items=480` | 24,192 | 16,512 |
| 16 | `num_items=640` | 32,256 | 22,016 |
| 24 | `num_items=960` | 48,384 | 33,024 |
| 32 | `num_items=1280` | 64,512 | 44,032 |
| 48 | `num_items=1920` | 96,768 | 66,048 |
| 64 | `num_items=2560` | 129,024 | 88,064 |
| 96 | `num_items=3840` | 193,536 | 132,096 |
| 128 | `num_items=5120` | 258,048 | 176,128 |
| 192 | `num_items=7680` | 387,072 | 264,192 |

## Generate instances

```bash
python library/generate.py dg012142 --seeds 1-10 --out instances/
python library/generate.py dg012142 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity 0.76.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
