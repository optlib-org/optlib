---
name: facility-location
description: Choosing sites and allocating customers - uncapacitated and capacitated facility location (single or multiple sourcing), p-median, p-center, set covering and maximal covering location, and hub location (single or multiple allocation).
---
Formulation
- Facility location: open y[i] binary and assignment x[i,j]. Each customer is served, sum_i x[i,j] = 1, with the strong linking x[i,j] <= y[i]. The aggregated sum_j x[i,j] <= n y[i] is weak.
- Capacitated: sum_j d[j] x[i,j] <= u[i] y[i], keeping x[i,j] <= y[i]. Single sourcing makes x binary. The redundant sum_i u[i] y[i] >= total demand strengthens the relaxation.
- p-median: sum_i y[i] = p and minimize sum d[j] c[i,j] x[i,j].
- p-center: minimize z with z >= sum_i c[i,j] x[i,j] for every customer j.
- Covering location: set covering sum over i in N(j) of y[i] >= 1, where N(j) holds the sites within the coverage radius of j.
- Maximal covering: z[j] <= sum over i in N(j) of y[i], z[j] <= 1, sum y <= p, maximize sum w[j] z[j].
- Single-allocation p-hub median:
  - x[i,k] = 1 when node i is allocated to hub k, x[k,k] is the hub indicator, x[i,k] <= x[k,k], sum_k x[i,k] = 1, sum_k x[k,k] = p.
  - Flow W[i,j] costs collection chi c[i,k] + transfer alpha c[k,m] + distribution delta c[m,j], with discount alpha < 1.
  - Linearize with hub-to-hub flow variables per origin (flow-based, about n^3 variables), or with path variables z[i,j,k,m] only when n is small (n^4).

Data that keeps instances hard
- Points uniform or clustered in a square, with costs = distance times demand.
- Euclidean p-median is often solved at the LP. Clustered points, perturbed or non-metric cost matrices, and p in a middle range make it harder.
- Fixed costs comparable to assignment costs, so the optimal number of open sites is intermediate rather than 1 or all.
- Capacity ratio total capacity / total demand of 1.5-5 for capacitated models. Tighter ratios with single sourcing are harder.
- Covering radius such that each customer has 2-6 candidate sites, and p too small for full coverage.
- Hubs: transfer discount alpha 0.2-0.9, collection and distribution factors above alpha, and dense origin-destination flows.

Planting a feasible solution
- Open a subset of sites (random or greedy) that meets p or capacity.
- Assign each customer to the nearest open site with remaining capacity (single sourcing: largest demands first).
- Then make capacities at least the planted load. For hubs, choose p hubs and allocate every node to its nearest hub.

Common mistakes
- Weak aggregated linking.
- p larger than the number of candidate sites.
- Customers outside every coverage radius in a covering model that requires coverage (infeasible).
- Hub path formulations that explode in size.
- Assigning demand to closed sites.
