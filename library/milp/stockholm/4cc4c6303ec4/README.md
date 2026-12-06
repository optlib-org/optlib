# Toll booth placement

Choose which directed roads to toll, minimizing $\sum_{a\in A} y_a$, to support a fixed traffic assignment that minimizes total travel time. Each toll $0\le t_a\le M y_a$ applies to all origin–destination pairs $k\in K$. The potential drop $p_{k,i}-p_{k,j}$ on road $a=(i,j)$ cannot exceed its cost $\ell_a+t_a$ and must be within $\epsilon_{k,a}$ of that cost when the fixed flow satisfies $f_{k,a}>\theta$.

- Entry: `stockholm/4cc4c6303ec4`; class: Location and layout
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator builds a two-way road grid with random block lengths, fixes one origin–destination pair and four lane counts, samples the other pairs and lane counts, and draws a traffic demand for each pair. At each junction, traffic splits among exits on shortest routes in proportion to their lane counts, and the resulting road loads give the delays that toll placement uses.
- MIPLIB instance: [stockholm](https://miplib.zib.de/instance_details_stockholm.html)
- Defined by: [MINTB: MINimize the number of Toll Booths](https://miplib2010.zib.de/contrib/submission2010/paul_rubin/description.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `junctions` | size | 36 | 16–1024 | Number of road junctions. The street network and the number of distinct commuter markets grow with the city. |
| `relative_tolerance` | difficulty | 0.0001 | 0.0–0.001 | Used-arc allowance as a fraction of its experienced delay. Smaller values tighten the equilibrium certificate. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 728 variables, and the median solve over 3 seeds takes 30.86 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `junctions=16` | 232 | 473 |
| 0.5 | `junctions=18` | 280 | 600 |
| 0.75 | `junctions=27` | 484 | 1,122 |
| 1 | `junctions=36` | 728 | 1,824 |
| 1.5 | `junctions=54` | 1,270 | 3,347 |
| 2 | `junctions=72` | 1,852 | 5,173 |
| 3 | `junctions=108` | 3,236 | 9,562 |
| 4 | `junctions=144` | 4,912 | 15,295 |
| 6 | `junctions=216` | 8,696 | 28,228 |
| 8 | `junctions=288` | 13,064 | 44,049 |
| 12 | `junctions=432` | 23,104 | 80,861 |
| 16 | `junctions=576` | 34,880 | 124,487 |
| 24 | `junctions=864` | 62,756 | 228,929 |
| 32 | `junctions=1152` | 95,252 | 354,617 |
| 48 | `junctions=1728` | 172,352 | 659,188 |
| 64 | `junctions=2304` | 262,144 | 1,013,100 |
| 96 | `junctions=3456` | 476,296 | 1,855,378 |

## Generate instances

```bash
python library/generate.py stockholm --seeds 1-10 --out instances/
python library/generate.py stockholm --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9276.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
