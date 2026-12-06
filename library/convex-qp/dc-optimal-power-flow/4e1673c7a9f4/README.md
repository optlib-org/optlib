# Direct current optimal power flow with quadratic generation costs

Choose generator outputs $p_{g}$ and bus voltage angles $\theta_{i}$ to minimize total quadratic generation cost. At each bus, generation and net inflow must cover demand $D_{i}$ and shunt consumption $S_{i}$. Outputs satisfy $\underline{p}_{g} \le p_{g} \le \bar{p}_{g}$, reference angles satisfy $\theta_{i} = \alpha_{i}$ for $i \in A$, and angle differences determine circuit flows subject to rating $R_{k}$ in both directions wherever $R_{k} > 0$.

- Entry: `dc-optimal-power-flow/4e1673c7a9f4`; class: Energy and utilities
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator lays out towns, each with a hub, a plant and randomly placed substations on local circuits; lines join neighboring hubs, sometimes with a parallel circuit. Line lengths set the reactances, flows from sampled bus angles give the loads and help size circuit ratings and generators, and sampled fuel prices and heat rates, together with unit capacity, give the generation costs.
- Reference: Zimmerman, Murillo-Sánchez (2025). [MATPOWER User’s Manual, Version 8.1](https://matpower.org/docs/MATPOWER-manual.pdf).
- Defined by: Zimmerman and Murillo-Sánchez (2025), [MATPOWER User’s Manual, Version 8.1](https://matpower.org/docs/MATPOWER-manual.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_buses` | size | 4056 | 3–16000 | Number of substations and plant buses. Increasing it grows the geographic network, transmission corridors, loads and fleet. |
| `rating_margin` | difficulty | 1e-06 | 0.0–2.0 | Fractional spare transfer capability above the baseline rating. Smaller values tighten rated circuits while retaining the planted operating point. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 6,604 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_buses=507` | 833 | 2,345 |
| 0.25 | `num_buses=1014` | 1,660 | 4,710 |
| 0.5 | `num_buses=2028` | 3,286 | 9,490 |
| 0.75 | `num_buses=3042` | 4,943 | 14,248 |
| 1 | `num_buses=4056` | 6,614 | 19,088 |
| 1.5 | `num_buses=6084` | 9,908 | 28,620 |
| 2 | `num_buses=8112` | 13,199 | 38,237 |
| 3 | `num_buses=12168` | 19,837 | 57,322 |
| 4 | `num_buses=16224` | 26,449 | 76,548 |
| 6 | `num_buses=24336` | 39,569 | 114,990 |
| 8 | `num_buses=32448` | 52,854 | 153,546 |
| 12 | `num_buses=48672` | 79,110 | 229,914 |
| 16 | `num_buses=64896` | 105,814 | 306,436 |
| 24 | `num_buses=97344` | 158,536 | 460,324 |
| 32 | `num_buses=129792` | 211,296 | 613,656 |
| 48 | `num_buses=194688` | 316,491 | 920,772 |

## Generate instances

```bash
python library/generate.py dc-optimal-power-flow --seeds 1-10 --out instances/
python library/generate.py dc-optimal-power-flow --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
