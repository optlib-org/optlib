# Patient transport to and from medical appointments

Choose vehicle routes $x_{v,i,j,w}$ and service start times $t_i$ to maximize the number of patients who receive every requested trip, $\sum_{p\in R} y_p$. Each vehicle can serve only eligible visits $E_v$ and must respect its capacity $C_v$, appointment-based time windows $[\underline{t}_i,\bar{t}_i]$ and availability windows $[a_{v,w},e_{v,w}]$. When $\gamma=1$, the same vehicle must serve both directions of a round trip.

- Entry: `patient-transportation-medical-appointments/c8572607c713`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Patient homes lie at random around two fixed medical centres; the first request is a noon round trip, and the other patients' trip directions and appointment times are sampled, as are the fleet's attributes. Each requested direction gives a pickup and a drop-off, and the possible vehicle moves follow from appointment windows, service times, vehicle shifts, patient categories, loads, capacities and straight-line travel times at 50 km/h, rounded up to whole minutes.
- Reference: Thomas, Cappart, Schaus, Rousseau. [082: Patient Transportation Problem](https://www.csplib.org/Problems/prob082/).
- Defined by: Thomas et al., [082: Patient Transportation Problem](https://www.csplib.org/Problems/prob082/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `max_wait_time` | difficulty | 30 | 30–60 | Minutes available for each direction. Smaller values tighten appointment windows. |
| `requests` | size | 10 | 10–60 | Number of patients requesting transport. |
| `same_vehicle_backward` | difficulty | True | fixed | Couple the two vehicle assignments for each round trip. |
| `vehicles` | size | 2 | 2–10 | Number of available vehicles. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,762 variables, and the median solve over 3 seeds takes 27.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `requests=10`, `vehicles=2` | 1,313 | 7,094 |
| 1.5 | `requests=15`, `vehicles=3` | 3,623 | 20,429 |
| 2 | `requests=20`, `vehicles=4` | 7,912 | 45,570 |
| 3 | `requests=30`, `vehicles=6` | 18,944 | 110,590 |
| 4 | `requests=40`, `vehicles=8` | 37,687 | 221,623 |
| 6 | `requests=60`, `vehicles=12` | 129,043 | 765,636 |
| 8 | `requests=80`, `vehicles=16` | 275,126 | 1,637,398 |
| 12 | `requests=120`, `vehicles=24` | 957,772 | 5,719,431 |

## Generate instances

```bash
python library/generate.py patient-transportation-medical-appointments --seeds 1-10 --out instances/
python library/generate.py patient-transportation-medical-appointments --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
