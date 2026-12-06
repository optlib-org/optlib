---
name: production-planning
description: Multi-period production and supply planning - lot sizing (single or multi-item, multi-level, families, setups, capacities, backlog, service levels), supply network planning, and extraction or harvest scheduling of blocks or stands over periods.
---
Formulation
- Inventory balance per item and period: s[i,t-1] + x[i,t] (+ b[i,t] - b[i,t-1] with backlog) = d[i,t] + s[i,t]. Use the stated initial inventory (often 0); impose no terminal condition the task does not state.
- Setup forcing x[i,t] <= M[i,t] * y[i,t] with the tightest valid M: min(capacity / unit usage, remaining demand from t to the horizon). A large constant M gives a weak relaxation and poor scaling.
- Capacity: sum_i (a[i] x[i,t] + st[i] y[i,t]) <= C[t]; setup times consume capacity.
- Families: a family setup z[f,t] that item setups require (y[i,t] <= z[f,t]), with family setup cost or time.
- Multi-level: production of a parent consumes r[j,i] units of each component, in the same period or after a lead time.
- Service level: a lower bound on the share of demand met on time, or backlog/lost sales with penalty costs.
- Supply networks: sites, lanes and periods; flow conservation per site, product and period, with production, transport and storage capacities and fixed costs for opening lanes or running lines.
- Extraction and harvest scheduling: binary "unit b handled by period t" (cumulative form) makes precedence a simple x[b,t] <= x[p,t] for each predecessor p. Add per-period capacities (mining or processing tonnage, harvest volume), discounted value, and, for harvests, adjacency (neighbours not cut in the same window) and even flow (volume between periods within a band).

Data that keeps instances hard
- Capacity utilisation around 80-95% of total demand load plus expected setup time. With loose capacity the problem decomposes into easy uncapacitated items.
- Setup to holding cost ratio such that the natural order cycle is 1.5-5 periods. Huge setup costs give one setup; tiny ones give lot-for-lot. Both are trivial.
- Demand: heterogeneous items, lumpy or seasonal demand with some zero periods, 10-50 periods.
- Extraction: block values from a spatially correlated field with negative-value waste blocks; precedence cones over 1-5 blocks above; per-period capacity close to total tonnage over the horizon.

Planting a feasible solution
- Build the plan first. For example, lot-for-lot or produce-early shifts that respect a load profile, or top-down extraction level by level. Then set capacities to at least the plan's per-period load times (1 + small slack) and demands consistent with it. Record the plan as the witness.
- Check that period-1 demand is producible from initial inventory and capacity.

Common mistakes
- Demand in early periods above capacity with zero initial inventory (infeasible).
- Forcing zero terminal inventory or backlog when the task does not say so.
- Mixing capacity units (hours versus units) between setup times and production.
