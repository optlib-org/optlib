# Optimal phasor measurement unit placement for full grid observability

The model minimizes the number of phasor measurement units installed, with $x_{i}=1$ if a unit is placed at bus $i \in V$. Each bus $i$ needs at least one unit in $N_{i}$, which includes the bus itself and its neighbors. With surplus bits $z_{i,\mu}$ chosen optimally, the quadratic penalty adds two per unobserved bus, so every optimal placement covers the grid.

- Entry: `pmu-placement-dominating-set-qubo/169d8c7f752c`; class: Location and layout
- Level: Scenario. Instances are built from a simulated application, following its rules. Buses sit on a grid with random offsets and are connected by a minimum-length spanning tree over neighboring grid positions. The shortest remaining candidate branches are added up to a target set by the branch-to-bus ratio of the IEEE 300-bus system, and the branches decide which buses each PMU observes.
- Reference: Jones, Kapit, Chang, Biagioni, Vaidhynathan, Graf, Jones (2020). [On the Computational Viability of Quantum Optimization for PMU Placement](https://arxiv.org/pdf/2001.04489).
- Defined by: Jones et al. (2020), [On the Computational Viability of Quantum Optimization for PMU Placement](https://arxiv.org/pdf/2001.04489). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_buses` | size | 36 | 3–2400 | Number of substations represented as buses in the generated transmission region. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 112 variables, and the median solve over 3 seeds takes 101.95 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_buses=4` | 12 | 0 |
| 0.25 | `num_buses=9` | 28 | 0 |
| 0.5 | `num_buses=18` | 57 | 0 |
| 0.75 | `num_buses=27` | 83 | 0 |
| 1 | `num_buses=36` | 110 | 0 |
| 1.5 | `num_buses=54` | 168 | 0 |
| 2 | `num_buses=72` | 224 | 0 |
| 3 | `num_buses=108` | 337 | 0 |
| 4 | `num_buses=144` | 443 | 0 |
| 6 | `num_buses=216` | 667 | 0 |
| 8 | `num_buses=288` | 890 | 0 |
| 12 | `num_buses=432` | 1,336 | 0 |
| 16 | `num_buses=576` | 1,790 | 0 |
| 24 | `num_buses=864` | 2,683 | 0 |
| 32 | `num_buses=1152` | 3,582 | 0 |
| 48 | `num_buses=1728` | 5,373 | 0 |
| 64 | `num_buses=2304` | 7,156 | 0 |
| 96 | `num_buses=3456` | 10,737 | 0 |
| 128 | `num_buses=4608` | 14,348 | 0 |
| 192 | `num_buses=6912` | 21,472 | 0 |
| 256 | `num_buses=9216` | 28,653 | 0 |
| 384 | `num_buses=13824` | 43,003 | 0 |
| 512 | `num_buses=18432` | 57,212 | 0 |
| 768 | `num_buses=27648` | 85,930 | 0 |
| 1024 | `num_buses=36864` | 114,565 | 0 |

## Generate instances

```bash
python library/generate.py pmu-placement-dominating-set-qubo --seeds 1-10 --out instances/
python library/generate.py pmu-placement-dominating-set-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
