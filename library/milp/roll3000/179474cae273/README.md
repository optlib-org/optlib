# Rolling stock and line planning

Decide how many train units of each type $j$ to assign to each trip $t$, which composition $c$ to run, and how many units start at each station $s$. Minimize total fleet cost $\sum_{j \in J} c^{\mathrm{fixed}}_{j} y^{\mathrm{tot}}_{j}$ while covering passenger demand, respecting train length limits, maintaining cyclic inventory balance, and avoiding incompatible transitions $\mathcal{I}$ between consecutive trips.

- Entry: `roll3000/179474cae273`; class: Transportation and routing
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Stations lie on a line and the trips follow a closed walk over them; train unit types have fixed seat capacities, and the compositions are all sequences of types within the train length limit. Each trip's two passenger demands are random up to the smallest capacity of the candidate compositions, and the planted composition is drawn at random.
- MIPLIB instance: [roll3000](https://miplib.zib.de/instance_details_roll3000.html)
- Defined by: Alfieri et al. (2006), [Efficient Circulation of Railway Rolling Stock](https://homepages.cwi.nl/~lex/files/1526-5447-2006-40-03-0378.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `max_units_per_train` | difficulty | 12 | 3–12 | Maximum train length in carriages (hard cap 12). |
| `num_stations` | size | 20 | 2–20 | Number of stations on the line. |
| `num_trips` | size | 150 | 5–160 | Number of trips in the timetable (cyclically ordered). |
| `num_types` | size | 5 | 1–5 | Number of train unit types. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 9,555 variables, and the median solve over 3 seeds takes 8.34 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_stations=2`, `num_trips=19`, `num_types=1` | 136 | 250 |
| 0.25 | `num_stations=5`, `num_trips=38`, `num_types=1` | 272 | 500 |
| 0.5 | `num_stations=10`, `num_trips=75`, `num_types=2` | 1,597 | 14,572 |
| 0.75 | `num_stations=15`, `num_trips=112`, `num_types=4` | 6,000 | 177,248 |
| 1 | `num_stations=20`, `num_trips=150`, `num_types=5` | 9,555 | 328,455 |
| 1.5 | `num_stations=30`, `num_trips=225`, `num_types=8` | 18,473 | 702,698 |
| 2 | `num_stations=40`, `num_trips=300`, `num_types=10` | 27,110 | 1,007,810 |
| 3 | `num_stations=60`, `num_trips=450`, `num_types=15` | 47,715 | 1,518,765 |
| 4 | `num_stations=80`, `num_trips=600`, `num_types=20` | 73,020 | 2,034,420 |
| 6 | `num_stations=120`, `num_trips=900`, `num_types=30` | 137,730 | 3,079,830 |
| 8 | `num_stations=160`, `num_trips=1200`, `num_types=40` | 221,240 | 4,144,040 |
| 12 | `num_stations=240`, `num_trips=1800`, `num_types=60` | 444,660 | 6,328,860 |

## Generate instances

```bash
python library/generate.py roll3000 --seeds 1-10 --out instances/
python library/generate.py roll3000 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by Gurobi 11.0.1.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity 0.5326.

## Provenance

- Written with the OPTLIB workflow 0.1.0.
- Added 2026-11-22.
