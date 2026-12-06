# Nash equilibrium in a bimatrix game

The model chooses strategy probabilities $x_{i}$ and $y_{j}$ for the row and column players, each distribution summing to one. It maximizes the players’ total expected payoff minus $\alpha+\beta$, where $\alpha$ and $\beta$ bound their respective payoffs from each pure response to the opponent’s distribution. The global maximum is zero, attained exactly when the strategies form a Nash equilibrium and both bounds are tight.

- Entry: `bimatrix-nash-equilibrium-qp/89d5ff60f554`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Both players have the same number of strategies, and every strategy pair has two random payoffs. In random games the payoffs are independent and uniform on [−1, 1]; in covariant games they are bivariate normal with one correlation for the whole game, fixed at 0 or 0.9 or drawn uniformly.
- Reference: Nishizaki (2008). [Nondominated equilibrium solutions of multiobjective two-person nonzero-sum games in normal and extensive forms](https://ousar.lib.okayama-u.ac.jp/files/public/1/14762/20160527202013288378/IWCIA0-5-2.pdf).
- Defined by: Nishizaki (2008), [Nondominated equilibrium solutions of multiobjective two-person nonzero-sum games in normal and extensive forms](https://ousar.lib.okayama-u.ac.jp/files/public/1/14762/20160527202013288378/IWCIA0-5-2.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `actions` | size | 9 | 2–320 | Number of pure strategies per player in the generated square game. The range includes the published 150- and 300-action benchmarks. |
| `game_class` | other | CovariantGame-Zero | fixed | Task parameter fixed at its supplied value (no validated range was declared) |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 20 variables, and the median solve over 3 seeds takes 10.56 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `actions=2` | 6 | 6 |
| 0.5 | `actions=4` | 10 | 10 |
| 0.75 | `actions=7` | 16 | 16 |
| 1 | `actions=9` | 20 | 20 |
| 1.5 | `actions=14` | 30 | 30 |
| 2 | `actions=18` | 38 | 38 |
| 3 | `actions=27` | 56 | 56 |
| 4 | `actions=36` | 74 | 74 |
| 6 | `actions=54` | 110 | 110 |
| 8 | `actions=72` | 146 | 146 |
| 12 | `actions=108` | 218 | 218 |
| 16 | `actions=144` | 290 | 290 |
| 24 | `actions=216` | 434 | 434 |
| 32 | `actions=288` | 578 | 578 |
| 48 | `actions=432` | 866 | 866 |
| 64 | `actions=576` | 1,154 | 1,154 |
| 96 | `actions=864` | 1,730 | 1,730 |
| 128 | `actions=1152` | 2,306 | 2,306 |
| 192 | `actions=1728` | 3,458 | 3,458 |
| 256 | `actions=2304` | 4,610 | 4,610 |

## Generate instances

```bash
python library/generate.py bimatrix-nash-equilibrium-qp --seeds 1-10 --out instances/
python library/generate.py bimatrix-nash-equilibrium-qp --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
