# Network-wide traffic signal timing with a store-and-forward model

Over $K$ cycles, choose stage green times $g_{k,j,i}$ and effective link green times $G_{k,z}$ to minimize the sum of squared queues $x_{h,z}^{2}$ weighted by inverse storage capacity $1/H_{z}$. Stage times must meet minimums $m_{j,i}$ and fit within each junction’s green budget $C-L_{j}$. Each link can use only green from stages that serve it, and queues must satisfy traffic flow balances and storage bounds $0\le x_{h,z}\le H_{z}$.

- Entry: `urban-traffic-signal-store-and-forward/987372235af4`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator builds a street grid with randomly spaced streets and assigns lanes by location. Street directions decide which links connect and which approaches share a signal stage, link lengths and lane counts give storage, and lane counts give discharge capacity. Random turning shares and demand intensities shape the traffic profiles, and the congested reference case takes its starting queues from a traffic simulation.
- Reference: Aboudolas, Papageorgiou, Kouvelas, Kosmatopoulos (2010). [A rolling-horizon quadratic-programming approach to the signal control problem in large-scale congested urban road networks](https://eprints.gla.ac.uk/81373/1/81373.pdf).
- Defined by: Aboudolas et al. (2010), [A rolling-horizon quadratic-programming approach to the signal control problem in large-scale congested urban road networks](https://eprints.gla.ac.uk/81373/1/81373.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_cycles` | size | 5 | 0–30 | Control cycles beyond the ten-cycle base horizon, giving every K from 10 to 40. |
| `allow_all_red_slack` | other | True | fixed | Select the inequality cycle budget when true. |
| `junctions` | size | 64 | 4–144 | Number of signalized intersections. Square counts give square grids, including 4×4 and 12×12. |
| `perfect_forecast` | data | True | fixed | True selects QPC-B and false selects QPC-A. |
| `scenario` | difficulty | 4 | 1–5 | Demand case in the paper's order, from very low demand through the fluctuating high peak. |
| `sensitivity` | data | True | fixed | Use perturbed turning fractions in the controller when true. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 9,856 variables, and the median solve over 3 seeds takes 0.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_cycles=1`, `junctions=8` | 912 | 824 |
| 0.25 | `additional_cycles=1`, `junctions=16` | 1,824 | 1,648 |
| 0.5 | `additional_cycles=2`, `junctions=32` | 3,968 | 3,584 |
| 0.75 | `additional_cycles=4`, `junctions=48` | 6,912 | 6,240 |
| 1 | `additional_cycles=5`, `junctions=64` | 9,856 | 8,896 |
| 1.5 | `additional_cycles=8`, `junctions=96` | 17,664 | 15,936 |
| 2 | `additional_cycles=10`, `junctions=128` | 26,112 | 23,552 |
| 3 | `additional_cycles=15`, `junctions=192` | 48,768 | 43,968 |
| 4 | `additional_cycles=20`, `junctions=256` | 77,824 | 70,144 |
| 6 | `additional_cycles=30`, `junctions=384` | 155,136 | 139,776 |
| 8 | `additional_cycles=40`, `junctions=512` | 258,048 | 232,448 |
| 12 | `additional_cycles=60`, `junctions=768` | 540,672 | 486,912 |

## Generate instances

```bash
python library/generate.py urban-traffic-signal-store-and-forward --seeds 1-10 --out instances/
python library/generate.py urban-traffic-signal-store-and-forward --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
