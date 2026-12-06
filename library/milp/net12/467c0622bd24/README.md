# Survivable network design with shared backup capacity

Choose which links to install ($x_{e}$) and how many capacity modules to buy ($y_{e}$) to minimize total installation and module costs. For each demand $q \in D$, select working and backup paths ($p_{0,q,a}$ and $p_{1,q,a}$) that share no physical link. On each arc $a \in A$, capacity $k y_{\ell_{a}}$ must cover the full working load plus the largest backup load triggered by failure of any single other link.

- Entry: `net12/467c0622bd24`; class: Network design and telecommunications
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each network starts as a ring of sites with extra links that are rewired at random, and links spanning shorter ring distances get the lower installation price first. Distinct origin–destination pairs are sampled with more weight on sites at the ends of longer links, demand volumes are random from 1 to 3, and every capacity module costs 1 and carries 8 units in each direction.
- MIPLIB instance: [net12](https://miplib.zib.de/instance_details_net12.html)
- Defined by: Belotti and Malucelli, [Shared Protection network design: valid inequalities and a decomposition approach](https://web.archive.org/web/20041030214425/http://www.elet.polimi.it:80/upload/belotti/papers/belotti_shared_protection.pdf). A publication by the authors of the publication MIPLIB cites, on the same application.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_demands` | size | 7 | 1–96 | Number of directed traffic demands. The service area also gains backbone sites as demand count grows. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,952 variables, and the median solve over 3 seeds takes 10.28 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_demands=1` | 250 | 430 |
| 0.25 | `num_demands=2` | 672 | 948 |
| 0.5 | `num_demands=4` | 1,764 | 2,170 |
| 0.75 | `num_demands=5` | 2,832 | 3,376 |
| 1 | `num_demands=7` | 3,952 | 4,528 |
| 1.5 | `num_demands=10` | 7,056 | 7,830 |
| 2 | `num_demands=14` | 9,864 | 10,710 |
| 3 | `num_demands=21` | 18,100 | 19,260 |
| 4 | `num_demands=28` | 24,120 | 25,420 |
| 6 | `num_demands=42` | 43,472 | 45,298 |
| 8 | `num_demands=56` | 57,948 | 60,082 |
| 12 | `num_demands=84` | 102,864 | 105,960 |
| 16 | `num_demands=112` | 137,136 | 140,904 |

## Generate instances

```bash
python library/generate.py net12 --seeds 1-10 --out instances/
python library/generate.py net12 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity 0.9541.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
