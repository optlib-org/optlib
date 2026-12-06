# Evolomino puzzle

The goal is to find any cell occupancies $x_{i}$ that preserve pre-drawn squares and leave shaded cells empty. Each block of orthogonally connected squares must contain exactly one square on an arrow. From tail to tip, each arrow must pass through at least two blocks, with each successive block formed by translating its predecessor and adding exactly one square.

- Entry: `evolomino-puzzle/39c278a0d673`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Arrows are random walks that favor going straight, and blocks are planted along each arrow so that each block is a shifted copy of the one before plus one square; these placements give the initial clues. On boards up to 14 by 14, clues are removed in random order as long as the solution stays unique; on larger boards, square clues are removed at random and some unused cells are shaded.
- Reference: Nikolaev, Myasnikov (2026). [An Integer Linear Programming Model for the Evolomino Puzzle](https://arxiv.org/pdf/2603.09483).
- Defined by: Nikolaev and Myasnikov (2026), [An Integer Linear Programming Model for the Evolomino Puzzle](https://arxiv.org/pdf/2603.09483). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `clue_removal` | difficulty | 0.6 | 0.1–0.9 | Probability of erasing each planted square clue when either board dimension exceeds 14. Smaller boards use exact uniqueness carving. |
| `num_columns` | size | 15 | 3–40 | Board width in cells. |
| `num_rows` | size | 5 | 3–40 | Board height in cells. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,479 variables, and the median solve over 3 seeds takes 23.49 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_columns=3`, `num_rows=3` | 118 | 392 |
| 0.25 | `num_columns=4`, `num_rows=3` | 140 | 527 |
| 0.5 | `num_columns=8`, `num_rows=3` | 501 | 2,856 |
| 0.75 | `num_columns=11`, `num_rows=4` | 1,225 | 9,468 |
| 1 | `num_columns=15`, `num_rows=5` | 5,158 | 63,563 |
| 1.5 | `num_columns=22`, `num_rows=8` | 4,873 | 69,075 |
| 2 | `num_columns=30`, `num_rows=10` | 13,080 | 234,773 |
| 3 | `num_columns=45`, `num_rows=15` | 29,184 | 791,624 |
| 4 | `num_columns=60`, `num_rows=20` | 59,110 | 1,791,590 |
| 6 | `num_columns=90`, `num_rows=30` | 30,887 | 671,389 |
| 8 | `num_columns=120`, `num_rows=40` | 97,661 | 3,124,704 |
| 12 | `num_columns=180`, `num_rows=60` | 34,191 | 476,011 |
| 16 | `num_columns=240`, `num_rows=80` | 56,646 | 1,209,578 |
| 24 | `num_columns=360`, `num_rows=120` | 161,384 | 4,410,183 |
| 32 | `num_columns=480`, `num_rows=160` | 125,973 | 1,952,472 |
| 48 | `num_columns=720`, `num_rows=240` | 217,651 | 2,324,164 |
| 64 | `num_columns=960`, `num_rows=320` | 356,905 | 2,302,765 |

## Generate instances

```bash
python library/generate.py evolomino-puzzle --seeds 1-10 --out instances/
python library/generate.py evolomino-puzzle --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
