# Optimal transmission switching under direct current power flow

Choose which lines in $S$ to energize ($x_{e}$) and how much power to generate ($\underline{p}_{n} \le p_{n} \le \bar{p}_{n}$) to meet demand $d_{n}$ at each bus while minimizing $\sum_{n \in N} c_{n} p_{n}$. The fixed spanning tree $T$ keeps the network connected. On energized lines, flow $f_{e}$ obeys the direct current power flow equation and directional limits $-u^{-}_{e} \le f_{e} \le u^{+}_{e}$, while open lines carry zero flow.

- Entry: `dc-optimal-transmission-switching/55724f431a9a`; class: Energy and utilities
- Level: Scenario. Instances are built from a simulated application, following its rules. Buses sit on a grid with random offsets and are connected first by a minimum-length spanning tree, then by the shortest remaining links. A randomly chosen spanning tree stays in service, and all other lines are switchable. Customer counts set baseline demand, which varies randomly by up to 10%; plant types and heat rates set generation costs, and line lengths and randomly assigned conductor types give the electrical properties.
- Reference: Pineda, Morales, Porras, Domínguez (2024). [Tight Big-Ms for Optimal Transmission Switching](https://arxiv.org/pdf/2306.02784).
- Defined by: Pineda et al. (2024), [Tight Big-Ms for Optimal Transmission Switching](https://arxiv.org/pdf/2306.02784). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_buses` | size | 12 | 0–250 | Number of substations beyond a 50-bus regional grid. |
| `rating_factor` | difficulty | 0.78 | 0.6–1.5 | Multiplier on usable circuit ampacity. Lower values tighten transmission limits while preserving the local-generation witness. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 259 variables, and the median solve over 3 seeds takes 13.72 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_buses=2` | 217 | 227 |
| 0.25 | `additional_buses=3` | 222 | 233 |
| 0.5 | `additional_buses=6` | 233 | 243 |
| 0.75 | `additional_buses=9` | 246 | 257 |
| 1 | `additional_buses=12` | 259 | 271 |
| 1.5 | `additional_buses=18` | 283 | 295 |
| 2 | `additional_buses=24` | 309 | 323 |
| 3 | `additional_buses=36` | 359 | 375 |
| 4 | `additional_buses=48` | 407 | 423 |
| 6 | `additional_buses=72` | 507 | 527 |
| 8 | `additional_buses=96` | 607 | 631 |
| 12 | `additional_buses=144` | 807 | 839 |
| 16 | `additional_buses=192` | 1,005 | 1,043 |
| 24 | `additional_buses=288` | 1,405 | 1,459 |
| 32 | `additional_buses=384` | 1,803 | 1,871 |
| 48 | `additional_buses=576` | 2,601 | 2,699 |
| 64 | `additional_buses=768` | 3,397 | 3,523 |
| 96 | `additional_buses=1152` | 4,993 | 5,179 |
| 128 | `additional_buses=1536` | 6,587 | 6,831 |
| 192 | `additional_buses=2304` | 9,777 | 10,139 |
| 256 | `additional_buses=3072` | 12,965 | 13,443 |
| 384 | `additional_buses=4608` | 19,343 | 20,055 |
| 512 | `additional_buses=6144` | 25,721 | 26,667 |
| 768 | `additional_buses=9216` | 38,479 | 39,895 |

## Generate instances

```bash
python library/generate.py dc-optimal-transmission-switching --seeds 1-10 --out instances/
python library/generate.py dc-optimal-transmission-switching --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
