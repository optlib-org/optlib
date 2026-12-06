# Land parcel selection for red-cockaded woodpecker conservation

Choose which available parcels $p \in A$ to buy upfront ($y_{p}=1$) within budget $b$ to maximize the final count of occupied territories $\sum_{r \in R} x_{s,H,r}$ averaged over scenarios $s \in S$. After the shared initial census $i_{r}$, a territory is occupied ($x_{s,t,r}=1$) exactly when its parcel $q_{r}$ is conserved and a sampled survival or dispersal connection reaches it from a territory occupied the previous year.

- Entry: `map10/884e3ea37418`; class: Production, supply chain and natural resources
- Level: Scenario. Instances are built from a simulated application, following its rules. Woodpecker territories are placed on a map, favoring pine habitat, and their locations group them into parcels and cluster the starting population. Parcel costs follow area rank, and ten possible futures are sampled year by year with a fixed survival probability and dispersal probabilities that depend on distance and the habitat quality of the destination.
- MIPLIB instance: [map10](https://miplib.zib.de/instance_details_map10.html)
- Defined by: Ahmadizadeh et al. (2010), [An Empirical Study of Optimization for Maximizing Diffusion in Networks](https://www.cs.cornell.edu/~kiyan/papers/cp2010-diffusion-networks.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `budget_fraction` | difficulty | 0.25 | 0.0–0.5 | Share of total acquisition cost available for purchases. Smaller shares tighten the budget. |
| `num_parcels` | size | 20 | 6–512 | Number of landscape blocks. Territory count and geographic extent scale with the number of blocks. |
| `survival_probability` | data | 0.8 | 0.65–0.8 | Annual probability of a survival edge, spanning the experimental rates. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 11,778 variables, and the median solve over 3 seeds takes 10.97 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_parcels=6` | 3,575 | 11,237 |
| 0.5 | `num_parcels=10` | 5,889 | 18,505 |
| 0.75 | `num_parcels=15` | 8,833 | 28,334 |
| 1 | `num_parcels=20` | 11,778 | 41,731 |
| 1.5 | `num_parcels=30` | 17,667 | 60,550 |
| 2 | `num_parcels=40` | 23,766 | 84,744 |
| 3 | `num_parcels=60` | 35,545 | 127,315 |
| 4 | `num_parcels=80` | 47,325 | 167,207 |
| 6 | `num_parcels=120` | 71,091 | 258,341 |
| 8 | `num_parcels=160` | 94,650 | 349,191 |
| 12 | `num_parcels=240` | 142,181 | 539,180 |
| 16 | `num_parcels=320` | 189,507 | 723,277 |
| 24 | `num_parcels=480` | 284,159 | 1,062,706 |
| 32 | `num_parcels=640` | 379,006 | 1,421,099 |

## Generate instances

```bash
python library/generate.py map10 --seeds 1-10 --out instances/
python library/generate.py map10 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.7364.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
