# Kidney exchange with bounded cycles

Among incompatible patient-donor pairs, select from the set $C$ of compatible two- and three-pair cycles, each of which allows every donor to give to the next pair’s patient. The binary choice $x_{c}$ indicates whether cycle $c$ is selected. Maximize the total weight of selected donations, counting $w_{i,j}$ for each donation $(i,j) \in A_{c}$ on a selected cycle, with each pair $i \in V$ in at most one selected cycle.

- Entry: `kidney-exchange-cycles/2d849a46f1b9`; class: Covering, partitioning and assignment
- Level: Scenario. Instances are built from a simulated application, following its rules. Incompatible patient–donor pairs are sampled from blood types, patient sensitization and a crossmatch probability that also depends on the patient's sex and the intended donor's relationship to the patient. Between pairs, blood-type compatibility and a random crossmatch based on the recipient's sensitization decide which donations are possible, and every cycle of two or three pairs along possible donations is a candidate exchange worth one point per transplant.
- Reference: Abraham, Blum, Sandholm (2007). [Clearing Algorithms for Barter Exchange Markets: Enabling Nationwide Kidney Exchanges](https://www.cs.cmu.edu/~sandholm/kidneyExchange.EC07.withGrantInfo.pdf).
- Defined by: Abraham et al. (2007), [Clearing Algorithms for Barter Exchange Markets: Enabling Nationwide Kidney Exchanges](https://www.cs.cmu.edu/~sandholm/kidneyExchange.EC07.withGrantInfo.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_pairs` | size | 185 | 25–1000 | Number of incompatible patient-donor pairs admitted to one clearing batch. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 30,805 variables, and the median solve over 3 seeds takes 12.96 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_pairs=25` | 73 | 20 |
| 0.25 | `num_pairs=46` | 310 | 38 |
| 0.5 | `num_pairs=92` | 3,811 | 89 |
| 0.75 | `num_pairs=139` | 11,079 | 136 |
| 1 | `num_pairs=185` | 25,520 | 184 |
| 1.5 | `num_pairs=278` | 92,091 | 278 |
| 2 | `num_pairs=370` | 233,334 | 370 |
| 3 | `num_pairs=555` | 867,107 | 555 |
| 4 | `num_pairs=740` | 1,950,816 | 740 |

## Generate instances

```bash
python library/generate.py kidney-exchange-cycles --seeds 1-10 --out instances/
python library/generate.py kidney-exchange-cycles --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
