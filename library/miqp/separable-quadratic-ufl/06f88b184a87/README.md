# Uncapacitated facility location with quadratic shipping costs

Choose which facilities to open ($y_{i}$) and what fraction $x_{i,j}$ of each customer's unit demand $d_{j}=1$ each open facility supplies. Minimize total cost, with a fixed cost $f_{i}$ for each open facility and a shipping cost $c_{i,j}x_{i,j}^{2}$ for each facility–customer pair. Each customer's fractions must sum to one, and open facilities have no capacity limit.

- Entry: `separable-quadratic-ufl/06f88b184a87`; class: Location and layout
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Facilities and customers are sampled around four town centers; each customer has unit demand and can be served by every facility. A facility's opening cost falls with its distance from its town center, and each quadratic shipping coefficient is two plus the east–west and north–south distances between the facility and the customer.
- Reference: Günlük, Linderoth (2010). [Perspective reformulations of mixed integer nonlinear programs with indicator variables](https://doi.org/10.1007/s10107-010-0360-z). Mathematical Programming 124, 183–205.
- Defined by: [squfl040-080](https://www.minlplib.org/squfl040-080.html). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_customers` | size | 28 | 4–640 | Number of customers requiring one shipment unit each. |
| `num_facilities` | size | 40 | 2–320 | Number of candidate sites at which a facility can open. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,160 variables, and the median solve over 3 seeds takes 16.5 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_customers=4`, `num_facilities=5` | 25 | 24 |
| 0.25 | `num_customers=7`, `num_facilities=10` | 80 | 77 |
| 0.5 | `num_customers=14`, `num_facilities=20` | 300 | 294 |
| 0.75 | `num_customers=21`, `num_facilities=30` | 660 | 651 |
| 1 | `num_customers=28`, `num_facilities=40` | 1,160 | 1,148 |
| 1.5 | `num_customers=42`, `num_facilities=60` | 2,580 | 2,562 |
| 2 | `num_customers=56`, `num_facilities=80` | 4,560 | 4,536 |
| 3 | `num_customers=84`, `num_facilities=120` | 10,200 | 10,164 |
| 4 | `num_customers=112`, `num_facilities=160` | 18,080 | 18,032 |
| 6 | `num_customers=168`, `num_facilities=240` | 40,560 | 40,488 |
| 8 | `num_customers=224`, `num_facilities=320` | 72,000 | 71,904 |
| 12 | `num_customers=336`, `num_facilities=480` | 161,760 | 161,616 |
| 16 | `num_customers=448`, `num_facilities=640` | 287,360 | 287,168 |
| 24 | `num_customers=672`, `num_facilities=960` | 646,080 | 645,792 |

## Generate instances

```bash
python library/generate.py separable-quadratic-ufl --seeds 1-10 --out instances/
python library/generate.py separable-quadratic-ufl --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
