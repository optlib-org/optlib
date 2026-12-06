---
name: knapsack-and-packing
description: Selecting or packing items under capacities - 0-1, bounded, multiple and multidimensional knapsack, generalized assignment, bin packing and cutting stock, two- and three-dimensional packing or nesting, and subset-sum or market-split equality systems.
---
Formulation
- Knapsack:
  - single: max p x subject to w x <= c;
  - multidimensional: m resource rows w[i] x <= b[i];
  - multiple: x[i,j] item i in knapsack j, with sum_j x[i,j] <= 1.
- Generalized assignment: every job to exactly one agent, agent capacities, minimize cost.
- Bin packing: x[i,b] and y[b], with sum_i w[i] x[i,b] <= C y[b] and sum_b x[i,b] = 1.
  - Limit the bins to an upper bound from first-fit decreasing, and break symmetry with y[b] >= y[b+1].
  - Cutting stock may instead use pattern columns.
- Geometric packing and nesting:
  - continuous or integer positions;
  - for every pair of items, relative-position binaries (left, right, below, above, and front or behind in 3D) of which at least one holds, each a big-M disjunction with M equal to the container dimension;
  - orientation binaries when rotation is allowed;
  - the item inside the container. Strip and nesting variants minimize the used length.
- Market split and subset sum: sum_j a[i,j] x[j] + s_plus[i] - s_minus[i] = d[i], minimizing total slack.

Data that keeps instances hard
- Knapsack correlation (Pisinger-style, weights w uniform in [1, R] with R = 1000-10000):
  - uncorrelated profits are easy;
  - weakly correlated: p = w + U[-R/10, R/10];
  - strongly correlated: p = w + R/10;
  - inverse strongly correlated and subset sum (p = w) are hard;
  - capacity about half the total weight, or a fraction h/(H+1) of it.
- Multidimensional: w[i,j] uniform in [0, 1000], capacity b[i] = alpha sum_j w[i,j] with tightness alpha 0.25-0.75, and profits correlated with total weight (sum_i w[i,j] / m + 500 U[0,1]).
- Generalized assignment (hard types): weights uniform in [1, 100], cost 111 - w + U[-10, 10] (inversely correlated), capacity 0.8 of total weight over the number of agents.
- Bin packing:
  - sizes uniform in [20, 100] with capacity 150;
  - triplet instances where each bin holds exactly three items filling it, so the lower bound sum(w)/C is tight and must be proven.
- Geometric: item sides 10-50% of the container side, total volume 70-95% of the container, integer dimensions.
- Market split: m rows, n = 10(m-1) columns, a uniform in [0, 99], d[i] = floor(sum_j a[i,j] / 2). The instances are extremely hard even when small.

Planting a feasible solution
- Knapsacks: a greedy selection within capacity. The empty set is feasible too, but a greedy one gives a useful witness value.
- Equalities: draw a binary x* and set d = A x*, which guarantees a zero-slack solution; record that the instance was built this way.
- Bin packing: first-fit decreasing. The bin bound comes from it.
- Geometric: cut the container recursively into pieces (guillotine cuts), use the pieces (optionally shrunk slightly) as items, and keep their positions as the witness.

Common mistakes
- Disjunctions with a huge M.
- Missing one of the relative-position options (which over-restricts the model).
- Rotations that swap dimensions inconsistently.
- An unbounded bin count.
- Equality right-hand sides not derived from a planted solution (often infeasible).
