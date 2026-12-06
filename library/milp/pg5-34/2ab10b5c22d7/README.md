# Multiproduct order allocation with partial shipments

A distributor selects customers $i \in C$ to serve using $w_i$ and chooses the fraction $x_{i,j}$ of each order line for product $j \in P$ to fill. It maximizes the sum of service rewards $k_i w_i$ and shipment revenues $r_{i,j} x_{i,j}$. Each product has limited stock $I_j$, and each selected customer must receive at least $\beta q_i$ units, or sixty percent of the total units ordered.

- Entry: `pg5-34/2ab10b5c22d7`; class: Production, supply chain and natural resources
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each customer has a random demand and fill revenue for every product, and a random fixed reward. Each product's stock is drawn from a range set by the customer count, and every customer has the same 60% minimum fill requirement.
- MIPLIB instance: [pg5_34](https://miplib.zib.de/instance_details_pg5_34.html)
- Defined by: Vujanic et al. (2014), [Large Scale Mixed-Integer Optimization: a Solution Method with Supply Chain Applications](https://mohajerinesfahani.github.io/Publications/conference/2014/MED.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_customers` | size | 50 | 1–900 | Number of customers beyond the product count. N = M + additional_customers preserves N > M throughout the profile range and permits all five published size pairs. |
| `num_products` | size | 18 | 2–200 | Number M of distinct products available for allocation. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,292 variables, and the median solve over 3 seeds takes 16.86 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_customers=6`, `num_products=2` | 24 | 18 |
| 0.25 | `additional_customers=12`, `num_products=4` | 80 | 36 |
| 0.5 | `additional_customers=25`, `num_products=9` | 340 | 77 |
| 0.75 | `additional_customers=38`, `num_products=14` | 780 | 118 |
| 1 | `additional_customers=50`, `num_products=18` | 1,292 | 154 |
| 1.5 | `additional_customers=75`, `num_products=27` | 2,856 | 231 |
| 2 | `additional_customers=100`, `num_products=36` | 5,032 | 308 |
| 3 | `additional_customers=150`, `num_products=54` | 11,220 | 462 |
| 4 | `additional_customers=200`, `num_products=72` | 19,856 | 616 |
| 6 | `additional_customers=300`, `num_products=108` | 44,472 | 924 |
| 8 | `additional_customers=400`, `num_products=144` | 78,880 | 1,232 |
| 12 | `additional_customers=600`, `num_products=216` | 177,072 | 1,848 |
| 16 | `additional_customers=800`, `num_products=288` | 314,432 | 2,464 |

## Generate instances

```bash
python library/generate.py pg5-34 --seeds 1-10 --out instances/
python library/generate.py pg5-34 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity 1.0.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
