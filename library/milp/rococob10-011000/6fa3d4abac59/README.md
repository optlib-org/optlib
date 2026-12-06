# Link capacity design and routing in telecommunications networks

Choose an equipment tier and copy count $(k,r) \in S_e$ for each link $e \in E$ using $z_{e,k,r}$, and a simple path for each demand pair $g \in G$ using $x_{g,e,d}$, to minimize total installation cost. Forward traffic $F_g$ and reverse traffic $R_g$ follow the same path in opposite directions. The load in each link direction must fit its installed capacity $\sum_{(k,r)\in S_e} C_{e,k,d}\,r\,z_{e,k,r}$.

- Entry: `rococob10-011000/6fa3d4abac59`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Sites lie at random within regions and are connected in a ring, and up to eight extra links are chosen by distance and hub status. Further traffic pairs favor hubs and interregional traffic, directional subscriber counts are drawn and sometimes split into demands, link prices follow distance and equipment, and the largest capacities cover the traffic carried along the ring.
- MIPLIB instance: [rococoB10-011000](https://miplib.zib.de/instance_details_rococoB10-011000.html)
- Defined by: [Rococo Problem : Description](https://web.archive.org/web/20070615191659/http://wwwex.prism.uvsq.fr:80/Rococo/pb.php). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `headroom` | difficulty | 1.0 | 1.0–1.8 | Directional capacity reserve factor. Increasing it relaxes equipment capacities while keeping demand and the installation tariff fixed for a given seed. |
| `node_count` | size | 6 | 4–80 | Number of telecommunications sites. Physical links and traffic endpoint pairs grow with the network. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 732 variables, and the median solve over 3 seeds takes 11.06 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `node_count=4` | 182 | 114 |
| 1 | `node_count=6` | 732 | 552 |
| 1.5 | `node_count=9` | 1,219 | 997 |
| 2 | `node_count=12` | 1,572 | 1,308 |
| 3 | `node_count=18` | 2,316 | 1,968 |
| 4 | `node_count=24` | 3,168 | 2,736 |
| 6 | `node_count=36` | 5,196 | 4,596 |
| 8 | `node_count=48` | 7,656 | 6,888 |
| 12 | `node_count=72` | 13,872 | 12,768 |
| 16 | `node_count=96` | 21,816 | 20,376 |
| 24 | `node_count=144` | 42,888 | 40,776 |
| 32 | `node_count=192` | 70,872 | 68,088 |
| 48 | `node_count=288` | 147,576 | 143,448 |
| 64 | `node_count=384` | 251,928 | 246,456 |
| 96 | `node_count=576` | 543,576 | 535,416 |

## Generate instances

```bash
python library/generate.py rococob10-011000 --seeds 1-10 --out instances/
python library/generate.py rococob10-011000 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.6697.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
