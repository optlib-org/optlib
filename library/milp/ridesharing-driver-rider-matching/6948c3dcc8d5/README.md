# Fixed-route ridesharing with flexible drivers and time windows

Assignments $x_{r,d,p,q}$ match riders to fixed routes with pickup before drop-off to maximize the number served. Each flexible driver either drives ($y_{u}=1$) or rides with another driver ($y_{u}=0$). On each occupied route, passenger counts must stay within $K_{d}$ on every leg, and one timetable must satisfy leg travel times $\tau_{d,k}$, the driver’s window $[e^{\mathrm{o}}_{d},\ell^{\mathrm{o}}_{d}]$, and each assigned rider’s window $[e^{\mathrm{r}}_{r},\ell^{\mathrm{r}}_{r}]$.

- Entry: `ridesharing-driver-rider-matching/6948c3dcc8d5`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Street lengths are random on a two-way road grid, and travel times give shortest routes for drivers traveling near a shared corridor. Ordinary riders take ordered stops and time windows from those trips, and flexible drivers request their own trips as passengers. Stop order decides the candidate matches and the segments each rider would occupy, and seat counts and rewards are random.
- Reference: Armant. [060: Ridesharing](https://www.csplib.org/Problems/prob060/).
- Defined by: Armant, [060: Ridesharing](https://www.csplib.org/Problems/prob060/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `drivers` | size | 20 | 20–150 | Number of offered routes, including shifter offers. |
| `locations` | size | 50 | 50–400 | Number of nodes in the road grid. |
| `rider_window` | difficulty | 24 | 15–60 | Ordinary rider window width in minutes. Increasing it permits more schedule flexibility for a given trip. |
| `riders` | size | 50 | 50–400 | Total request count, including shifter requests. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,089 variables, and the median solve over 3 seeds takes 24.38 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `drivers=20`, `locations=50`, `riders=50` | 1,101 | 2,000 |
| 1.5 | `drivers=30`, `locations=75`, `riders=75` | 2,110 | 3,880 |
| 2 | `drivers=40`, `locations=100`, `riders=100` | 3,822 | 7,140 |
| 3 | `drivers=60`, `locations=150`, `riders=150` | 7,200 | 13,732 |
| 4 | `drivers=80`, `locations=200`, `riders=200` | 14,441 | 27,861 |
| 6 | `drivers=120`, `locations=300`, `riders=300` | 27,727 | 54,060 |
| 8 | `drivers=160`, `locations=400`, `riders=400` | 51,623 | 101,477 |
| 12 | `drivers=240`, `locations=600`, `riders=600` | 100,438 | 198,292 |
| 16 | `drivers=320`, `locations=800`, `riders=800` | 173,521 | 343,029 |
| 24 | `drivers=480`, `locations=1200`, `riders=1200` | 416,668 | 827,836 |

## Generate instances

```bash
python library/generate.py ridesharing-driver-rider-matching --seeds 1-10 --out instances/
python library/generate.py ridesharing-driver-rider-matching --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
