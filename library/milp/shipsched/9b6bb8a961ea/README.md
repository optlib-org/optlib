# Ship scheduling on the Kiel Canal

Choose route entry and arrival times $d_{i,k}$, siding waits $w_{i,e}$ and passage orders $z_{e,i,j}$ to minimize total arrival delay $\sum_{i \in I}(d_{i,m_i}-r_i-D_i)$ relative to sailing directly from release. Ships sail at fixed speeds and must maintain clearance when following one another. Opposing ships may meet on a transit reach only if its passage class permits it.

- Entry: `shipsched/9b6bb8a961ea`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator draws a canal layout, passage limits, ship endpoints and traffic groups, then samples the ships present during a two-hour window of a timetable. A ship's endpoints and direction decide which segments it visits, its group sets its speed, and overlapping passages, traffic groups and segment limits decide where ships need separation and for how long.
- MIPLIB instance: [shipsched](https://miplib.zib.de/instance_details_shipsched.html)
- Defined by: Lübbecke et al., [Ship Traffic Optimization for the Kiel Canal](https://optimization-online.org/wp-content/uploads/2014/12/4681.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_ships` | size | 14 | 6–224 | Number of requests retained after two-hour filtering and biased removal. Counts above 35 scale the experiment. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,289 variables, and the median solve over 3 seeds takes 21.1 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_ships=6` | 402 | 510 |
| 0.5 | `num_ships=7` | 461 | 584 |
| 0.75 | `num_ships=10` | 820 | 1,151 |
| 1 | `num_ships=14` | 1,340 | 1,995 |
| 1.5 | `num_ships=21` | 2,726 | 4,438 |
| 2 | `num_ships=28` | 4,515 | 7,641 |
| 3 | `num_ships=42` | 9,002 | 15,957 |
| 4 | `num_ships=56` | 15,765 | 28,804 |
| 6 | `num_ships=84` | 36,242 | 68,386 |
| 8 | `num_ships=112` | 58,876 | 112,261 |
| 12 | `num_ships=168` | 136,568 | 264,928 |
| 16 | `num_ships=224` | 239,228 | 467,515 |

## Generate instances

```bash
python library/generate.py shipsched --seeds 1-10 --out instances/
python library/generate.py shipsched --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.8925.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
