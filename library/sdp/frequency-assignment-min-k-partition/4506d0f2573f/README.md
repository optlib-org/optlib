# Semidefinite relaxation of minimum-interference frequency assignment

For $k$ channels, the model chooses transceiver correlations $X_{i,j}$ to minimize total relaxed interference, with each soft pair $(i,j) \in S$ contributing $w_{i,j}(1+(k-1)X_{i,j})/k$. The correlations form a positive semidefinite matrix with $X_{i,i}=1$. The distinct-channel value $-1/(k-1)$ fixes the correlation for each hard pair in $H$ and gives a lower bound for each soft pair in $S$.

- Entry: `frequency-assignment-min-k-partition/4506d0f2573f`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Random site locations, antenna orientations and radio powers give an interference score for every pair of transceivers. Pairs on different planted channels qualify for hard separation, same-site pairs first and higher scores first within each group, and the other pairs get weights in score order, scaled to the minimum, median and maximum of the original instance.
- Reference: Burer, Monteiro, Zhang (2001). [A Computational Study of a Gradient-Based Log-Barrier Algorithm for a Class of Large-Scale SDPs](https://optimization-online.org/wp-content/uploads/2001/06/341.pdf).
- Defined by: Burer et al. (2001), [A Computational Study of a Gradient-Based Log-Barrier Algorithm for a Class of Large-Scale SDPs](https://optimization-online.org/wp-content/uploads/2001/06/341.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_channels` | difficulty | 50 | 2–64 | Available channel count. Fewer channels force more reuse in an assignment and change the correlation bound in the SDP. |
| `num_transceivers` | size | 76 | 12–1392 | Number of installed transceivers. Increasing it adds sites, transceivers and their pairwise interactions. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 5,582 variables, and the median solve over 3 seeds takes 17.81 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_transceivers=12` | 140 | 78 |
| 0.25 | `num_transceivers=19` | 349 | 190 |
| 0.5 | `num_transceivers=38` | 1,396 | 741 |
| 0.75 | `num_transceivers=57` | 3,140 | 1,653 |
| 1 | `num_transceivers=76` | 5,582 | 2,926 |
| 1.5 | `num_transceivers=114` | 12,557 | 6,555 |
| 2 | `num_transceivers=152` | 22,322 | 11,628 |
| 3 | `num_transceivers=228` | 50,220 | 26,106 |
| 4 | `num_transceivers=304` | 89,276 | 46,360 |
| 6 | `num_transceivers=456` | 200,864 | 104,196 |
| 8 | `num_transceivers=608` | 357,085 | 185,136 |
| 12 | `num_transceivers=912` | 803,426 | 416,328 |
| 16 | `num_transceivers=1216` | 1,428,299 | 739,936 |
| 24 | `num_transceivers=1824` | 3,213,641 | 1,664,400 |

## Generate instances

```bash
python library/generate.py frequency-assignment-min-k-partition --seeds 1-10 --out instances/
python library/generate.py frequency-assignment-min-k-partition --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
