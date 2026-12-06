# Flight gate assignment to minimize passenger walking time

The binary variable $x_{i,a}$ indicates whether flight $i$ uses gate $a$ from arrival through departure. The objective minimizes total passenger walking time from check-in to gates, from gates to baggage claim, and between connecting flights. Quadratic penalties enforce exactly one gate per flight and prevent flights in a conflicting pair $(i,j) \in P$ from sharing a gate during the earlier flight’s stay or its clearance buffer.

- Entry: `flight-gate-assignment-qubo/ec64afaabce5`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Flights arrive in groups with random arrival offsets, turnaround times and passenger loads. Gate locations and sampled walking speeds give walking times, the schedule and the longest sampled clearance time decide which flights conflict, and the schedule guides the choice of transfer connections, whose random passenger counts, subtracted from the loads, leave the passengers who use baggage claim or check-in.
- Reference: Stollenwerk, Lobe, Jung (2018). [Flight Gate Assignment with a Quantum Annealer](https://arxiv.org/pdf/1811.09465).
- Defined by: Stollenwerk et al. (2018), [Flight Gate Assignment with a Quantum Annealer](https://arxiv.org/pdf/1811.09465). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_flights` | size | 36 | 2–288 | Number of aircraft visits. Peak bank size also scales the terminal's gate count. |
| `spare_gates` | difficulty | 0 | 0–10 | Additional gates above the base terminal capacity. Fewer spare gates tighten competition during arrival banks. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 216 variables, and the median solve over 3 seeds takes 26.57 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_flights=4` | 8 | 0 |
| 0.25 | `num_flights=9` | 18 | 0 |
| 0.5 | `num_flights=18` | 54 | 0 |
| 0.75 | `num_flights=27` | 135 | 0 |
| 1 | `num_flights=36` | 216 | 0 |
| 1.5 | `num_flights=54` | 486 | 0 |
| 2 | `num_flights=72` | 864 | 0 |
| 3 | `num_flights=108` | 1,944 | 0 |
| 4 | `num_flights=144` | 3,456 | 0 |
| 6 | `num_flights=216` | 7,776 | 0 |
| 8 | `num_flights=288` | 13,824 | 0 |

## Generate instances

```bash
python library/generate.py flight-gate-assignment-qubo --seeds 1-10 --out instances/
python library/generate.py flight-gate-assignment-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
