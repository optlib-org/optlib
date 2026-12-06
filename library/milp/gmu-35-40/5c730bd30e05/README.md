# Timber harvest scheduling with limits on contiguous opening size

Harvest decisions $x_{g,t}$ assign connected openings $g\in\mathcal{G}$ to periods $t\in T$ to maximize discounted net timber revenue. Each opening covers at most 40 hectares, simultaneous openings cannot share a boundary, and each stand $i\in I$ may be cut at most once upon reaching harvest age or later. Consecutive harvest volumes satisfy $\ell h_{t-1}\le h_t\le u h_{t-1}$, and area-weighted mean ending age must reach or exceed its initial level $\tau$.

- Entry: `gmu-35-40/5c730bd30e05`; class: Production, supply chain and natural resources
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator draws a forest map with random stand boundaries and enumerates, from shared boundaries and stand areas, every connected harvest opening of at most 40 hectares. Stand ages follow a prescribed age distribution, each stand has a random net timber price, and stand area, age at harvest and price give harvest eligibility, timber volume and discounted revenue.
- MIPLIB instance: [gmu-35-40](https://miplib.zib.de/instance_details_gmu-35-40.html)
- Defined by: Könnyű and Tóth (2012), [A Cutting Plane Method for Solving Harvest Scheduling Models with Area Restrictions](https://faculty.washington.edu/toths/Publications/Konnyu_Toth_EJOR.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `flow_tolerance` | difficulty | 0.05 | 0.05–0.35 | Allowed fractional change in either direction between consecutive harvest volumes. Smaller values tighten even flow. |
| `num_management_units` | size | 16 | 8–512 | Number of original stands in the polygon map. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 145 variables, and the median solve over 3 seeds takes 15.51 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_management_units=8` | 75 | 92 |
| 0.75 | `num_management_units=12` | 105 | 136 |
| 1 | `num_management_units=16` | 145 | 185 |
| 1.5 | `num_management_units=24` | 235 | 303 |
| 2 | `num_management_units=32` | 325 | 406 |
| 3 | `num_management_units=48` | 490 | 642 |
| 4 | `num_management_units=64` | 735 | 878 |
| 6 | `num_management_units=96` | 1,065 | 1,340 |
| 8 | `num_management_units=128` | 1,360 | 1,827 |
| 12 | `num_management_units=192` | 2,170 | 2,786 |
| 16 | `num_management_units=256` | 2,840 | 3,715 |
| 24 | `num_management_units=384` | 4,300 | 5,633 |
| 32 | `num_management_units=512` | 5,775 | 7,681 |
| 48 | `num_management_units=768` | 8,800 | 11,597 |
| 64 | `num_management_units=1024` | 11,715 | 15,523 |
| 96 | `num_management_units=1536` | 17,630 | 23,430 |
| 128 | `num_management_units=2048` | 23,655 | 31,437 |
| 192 | `num_management_units=3072` | 35,620 | 47,366 |
| 256 | `num_management_units=4096` | 47,530 | 63,300 |
| 384 | `num_management_units=6144` | 71,290 | 95,288 |
| 512 | `num_management_units=8192` | 95,430 | 127,356 |
| 768 | `num_management_units=12288` | 143,300 | 191,327 |
| 1024 | `num_management_units=16384` | 191,330 | 255,793 |

## Generate instances

```bash
python library/generate.py gmu-35-40 --seeds 1-10 --out instances/
python library/generate.py gmu-35-40 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9426.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
