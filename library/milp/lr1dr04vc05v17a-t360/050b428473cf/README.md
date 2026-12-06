# Maritime inventory routing

Choose voyages and exits from service $x_{k,a}$ and vessel waits $w_{k,a}$ to move full cargoes $Q_k$ from one exporter to receiving ports. Minimize voyage and exit costs $c_{k,a} x_{k,a}$ plus penalties $p_{j,t} u_{j,t}$ for lost production or unmet demand. Vessel releases $A_{k,j,t}$ and sailing times constrain the schedule, daily berth limits $B_j$ restrict cargo transfers, and daily stock must satisfy $\ell_{j,t} \le s_{j,t} \le h_{j,t}$.

- Entry: `lr1dr04vc05v17a-t360/050b428473cf`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Receiving ports get consumption rates and tank sizes, production equals their total daily demand, and sailing distances, vessel speeds, cargo capacities and release dates are drawn at random. Release dates decide where vessels enter the network; distance and speed decide which voyages fit within the horizon after one handling day and, with cargo capacity, what each voyage costs.
- MIPLIB instance: [lr1dr04vc05v17a-t360](https://miplib.zib.de/instance_details_lr1dr04vc05v17a-t360.html)
- Defined by: Papageorgiou (2013), [A Mixed-Integer Linear Programming Formulation for “Group 2” Maritime Inventory Routing Instances](https://mirplib.scl.gatech.edu/sites/default/files/Group2_MIP_Model.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_discharging_ports` | size | 1 | 1–32 | Number of LNG receiving terminals. Their contracts determine production scale and their count scales the fleet. |
| `num_periods` | size | 56 | 45–512 | Number of operating days. The range includes the reference horizon of 360 days. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 847 variables, and the median solve over 3 seeds takes 12.6 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_discharging_ports=1`, `num_periods=45` | 668 | 364 |
| 1 | `num_discharging_ports=1`, `num_periods=56` | 844 | 452 |
| 1.5 | `num_discharging_ports=2`, `num_periods=84` | 2,933 | 1,266 |
| 2 | `num_discharging_ports=2`, `num_periods=112` | 3,941 | 1,686 |
| 3 | `num_discharging_ports=3`, `num_periods=168` | 10,544 | 4,040 |
| 4 | `num_discharging_ports=4`, `num_periods=224` | 22,053 | 7,850 |
| 6 | `num_discharging_ports=6`, `num_periods=336` | 47,842 | 16,474 |
| 8 | `num_discharging_ports=8`, `num_periods=448` | 83,549 | 28,234 |
| 12 | `num_discharging_ports=12`, `num_periods=672` | 184,490 | 61,162 |
| 16 | `num_discharging_ports=16`, `num_periods=896` | 324,793 | 106,634 |

## Generate instances

```bash
python library/generate.py lr1dr04vc05v17a-t360 --seeds 1-10 --out instances/
python library/generate.py lr1dr04vc05v17a-t360 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
