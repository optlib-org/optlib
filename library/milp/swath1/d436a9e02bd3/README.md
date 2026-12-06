# Shortest radar surveillance tour

The mission starts at the base, images each swath exactly once, and returns to the base. The planner selects directed arcs $x_{i,p,j,q}$ from the available transitions $A$, choosing both the visit order $u_{i}$ and one of four directed traversals for each imaging swath. The objective is to minimize the total distance $z$ traveled along and between swaths.

- Entry: `swath1/d436a9e02bd3`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Each imaging swath is a rectangle with a random center near a grid point, random dimensions and a random orientation. The connections of two random tours from the base and back are kept, the others are sampled among the up to six nearest swaths, and a connection's length is the distance scanned in the departing swath plus the straight-line distance to the next entry point.
- MIPLIB instance: [swath1](https://miplib.zib.de/instance_details_swath1.html)
- Defined by: Panton and Elbers (1999), [Mission Planning for Synthetic Aperture Radar Surveillance](https://gams.com/51/gamslib_ml/libhtml/gamslib_swath.html). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `arcs_per_node` | difficulty | 16 | 3–16 | Exact number of available outgoing transitions per valid node. Smaller values restrict the choice of successors. |
| `swath_count` | size | 20 | 6–160 | Number of rectangular imaging swaths in the synthetic scene. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,457 variables, and the median solve over 3 seeds takes 118.85 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `swath_count=6` | 449 | 104 |
| 0.5 | `swath_count=10` | 738 | 183 |
| 0.75 | `swath_count=15` | 1,098 | 280 |
| 1 | `swath_count=20` | 1,457 | 371 |
| 1.5 | `swath_count=30` | 2,179 | 563 |
| 2 | `swath_count=40` | 2,900 | 755 |
| 3 | `swath_count=60` | 4,339 | 1,138 |
| 4 | `swath_count=80` | 5,777 | 1,514 |
| 6 | `swath_count=120` | 8,658 | 2,277 |
| 8 | `swath_count=160` | 11,538 | 3,035 |
| 12 | `swath_count=240` | 17,301 | 4,561 |
| 16 | `swath_count=320` | 23,058 | 6,075 |
| 24 | `swath_count=480` | 34,582 | 9,123 |
| 32 | `swath_count=640` | 46,101 | 12,161 |
| 48 | `swath_count=960` | 69,141 | 18,241 |
| 64 | `swath_count=1280` | 92,180 | 24,320 |
| 96 | `swath_count=1920` | 138,257 | 36,473 |
| 128 | `swath_count=2560` | 184,336 | 48,631 |
| 192 | `swath_count=3840` | 276,501 | 72,962 |
| 256 | `swath_count=5120` | 368,658 | 97,277 |

## Generate instances

```bash
python library/generate.py swath1 --seeds 1-10 --out instances/
python library/generate.py swath1 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.6916.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
