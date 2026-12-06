# Single-sink network loading

Choose cable counts $x_{e,t}$ and directional traffic flows $f_{e,r}$ to route traffic from all sources to one switching center while minimizing installation cost $\sum_{e \in E}\sum_{t \in T}\ell_e c_t x_{e,t}$. Traffic may split across paths, provided each site meets its net outflow requirement $b_v$ and both directions together use at most the installed capacity $\sum_{t \in T}a_t x_{e,t}$ on each link $e$.

- Entry: `50v-10/a448f3032cc9`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Random site locations and target degrees decide which nearby sites are linked, and each link's length and cable costs follow from its endpoints and the cable catalog. The switching center is either random or the site that minimizes the greatest network distance to any site, and the other sites are selected independently as traffic sources, each with a random demand.
- MIPLIB instance: [50v-10](https://miplib.zib.de/instance_details_50v-10.html)
- Defined by: Salman et al. (2008), [Solving the Capacitated Local Access Network Design Problem](https://www.contrib.andrew.cmu.edu/~ravi/ijoc08.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `center_sink` | data | False | fixed | Choose a graph center when true and a uniformly random site otherwise. |
| `full_catalog` | data | False | fixed | Offer all nine cable types when true and types 1, 3, 5 and 7 otherwise. |
| `high_demand` | difficulty | False | fixed | Raises the upper endpoint of the source demand distribution from 30 to 60 bandwidth units. |
| `num_nodes` | size | 20 | 8–320 | Number of physical network sites. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 318 variables, and the median solve over 3 seeds takes 19.31 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_nodes=8` | 84 | 22 |
| 0.5 | `num_nodes=10` | 120 | 30 |
| 0.75 | `num_nodes=15` | 225 | 52 |
| 1 | `num_nodes=20` | 327 | 74 |
| 1.5 | `num_nodes=30` | 408 | 98 |
| 2 | `num_nodes=40` | 531 | 128 |
| 3 | `num_nodes=60` | 756 | 186 |
| 4 | `num_nodes=80` | 1,098 | 263 |
| 6 | `num_nodes=120` | 1,668 | 398 |
| 8 | `num_nodes=160` | 2,256 | 536 |
| 12 | `num_nodes=240` | 3,363 | 800 |
| 16 | `num_nodes=320` | 4,410 | 1,055 |
| 24 | `num_nodes=480` | 6,756 | 1,606 |
| 32 | `num_nodes=640` | 8,772 | 2,102 |
| 48 | `num_nodes=960` | 13,530 | 3,215 |
| 64 | `num_nodes=1280` | 17,664 | 4,224 |
| 96 | `num_nodes=1920` | 26,910 | 6,405 |
| 128 | `num_nodes=2560` | 35,640 | 8,500 |
| 192 | `num_nodes=3840` | 54,006 | 12,841 |
| 256 | `num_nodes=5120` | 72,720 | 17,240 |
| 384 | `num_nodes=7680` | 107,682 | 25,627 |
| 512 | `num_nodes=10240` | 144,204 | 34,274 |

## Generate instances

```bash
python library/generate.py 50v-10 --seeds 1-10 --out instances/
python library/generate.py 50v-10 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.8384.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
