---
name: network-flow-and-design
description: Flow and design decisions on a graph - fixed-charge network flow and transportation, capacitated multicommodity network design, network loading with modular capacities, unsplittable routing, telecommunication dimensioning, arborescence or Steiner flows, and line planning with frequencies.
---
Formulation
- Conservation at every node and commodity: outflow - inflow = supply (positive), -demand (negative) or 0. Supplies balance demands or a dummy absorbs the excess.
- Fixed charge: x[a] <= U[a] y[a] with the tightest U.
  - Transportation: U[i,j] = min(s[i], d[j]).
  - Network flow: arc capacity, or the total supply if smaller.
- Multicommodity design:
  - capacity sum_k x[k,a] <= u[a] y[a];
  - the strong linking x[k,a] <= min(d[k], u[a]) y[a], which closes most of the gap and is the standard strong formulation.
- Network loading and dimensioning: integer modules z[a,m] of sizes C[m], with sum_k x[k,a] <= sum_m C[m] z[a,m].
  - Undirected links share one capacity across both directions.
  - Unsplittable routing uses binary x[k,a] with conservation in units of 1 and demand-weighted capacity.
- Arborescence and Steiner flows: flow from a root to terminals and x[k,a] <= y[a] per terminal (strong), or an aggregated x[a] <= (n-1) y[a] (weak).
- Line planning: frequencies f[l] >= 0 (integer) for candidate lines. Each edge's capacity sum over lines through it of cap f[l] covers its demand, with fixed costs per opened line and costs per frequency.

Data that keeps instances hard
- Graphs are connected (start from a spanning tree), with average degree 3-6: random geometric graphs, grids with perturbations, or backbone plus access topologies.
- Variable costs come from distances. Fixed costs are large relative to variable costs (fixed share of the total cost 30-70%) and capacities are tight: about 0.2-0.6 of total demand per arc, so several arcs must be opened. Loose capacities and small fixed costs make design trivial.
- Many commodities (10-200 origin-destination pairs) with dispersed origins and demands, for example uniform 5-25.
- Module sizes in increasing steps with economies of scale (cost per unit falls with size).

Planting a feasible solution
- Route each commodity along a shortest path under estimated costs and open the arcs it uses.
- Then raise each used arc's capacity to at least its planted load (modules: ceil(load / C)).
- The routing and openings are the witness. For trees, take a shortest-path tree from the root and open its arcs.

Common mistakes
- Unbalanced supplies (infeasible).
- A big-M equal to total supply when the arc capacity is smaller.
- Directed arcs where the task means undirected links, which double-counts or misses shared capacity.
- Commodities with unreachable destinations.
