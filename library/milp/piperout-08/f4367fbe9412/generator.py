import random
import pyscipopt
from collections import deque
from typing import List

DATA_FIELDS = {
    "grid_size": "N: number of cells along each side of the cubic grid; vertices indexed 0..N^3-1 by x*N^2 + y*N + z with x,y,z in [0,N-1]",
    "blocked": "list of vertex indices of blocked (closed) cells; a pipe path cannot use these vertices or incident edges",
    "pipes": "list of [start_vertex, goal_vertex] for each pipe; start/goal are open vertices and may be equal only for degenerate zero-length pipes",
    "edges": "list of undirected edges [u,v] with u<v between adjacent open vertices (6-neighbor grid); each edge has unit cost and can be traversed in either direction",
    "K": "number of pipes (integer), equal to len(pipes)"
}

SOLUTION_FIELDS = {
    "routes": "list of length K; routes[k] is ordered list of directed edges [u,v] (vertex indices) forming the path of pipe k from its start to its goal in a model solution"
}


def _neighbor_indices(v: int, N: int) -> List[int]:
    x = v // (N * N)
    y = (v % (N * N)) // N
    z = v % N
    res = []
    if x > 0:
        res.append(v - N * N)
    if x < N - 1:
        res.append(v + N * N)
    if y > 0:
        res.append(v - N)
    if y < N - 1:
        res.append(v + N)
    if z > 0:
        res.append(v - 1)
    if z < N - 1:
        res.append(v + 1)
    return res


def _shortest_path(start: int, goal: int, open_mask: List[bool], occupied: set, N: int):
    if start == goal:
        return []
    parent = [-1] * (N * N * N)
    q = deque([start])
    parent[start] = start
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        for nb in _neighbor_indices(cur, N):
            if open_mask[nb] and nb not in occupied and parent[nb] == -1:
                parent[nb] = cur
                q.append(nb)
    if parent[goal] == -1:
        return None
    path_vertices = []
    cur = goal
    while cur != start:
        path_vertices.append(cur)
        cur = parent[cur]
    path_vertices.append(start)
    path_vertices.reverse()
    return [[path_vertices[i], path_vertices[i + 1]] for i in range(len(path_vertices) - 1)]


def _components(open_mask: List[bool], total: int, N: int):
    comp_id = [-1] * total
    comps = []
    for v in range(total):
        if open_mask[v] and comp_id[v] == -1:
            c = len(comps)
            comp_list = []
            q = deque([v])
            comp_id[v] = c
            while q:
                u = q.popleft()
                comp_list.append(u)
                for nb in _neighbor_indices(u, N):
                    if open_mask[nb] and comp_id[nb] == -1:
                        comp_id[nb] = c
                        q.append(nb)
            comps.append(comp_list)
    return comp_id, comps


def generate_data(seed: int, profile: dict) -> dict:
    N = int(profile["grid_size"])
    requested_K = int(profile["num_pipes"])
    obs_density = float(profile["obstacle_density"])
    total = N * N * N
    rng = random.Random(seed)

    open_mask = [True] * total
    blocked_count = int(obs_density * total)
    blocked_count = max(0, min(blocked_count, total))
    blocked = set(rng.sample(range(total), blocked_count))
    for b in blocked:
        open_mask[b] = False

    # Ensure the open-cell graph is connected: unblock cells along BFS paths
    # from the largest open component to every other open component.
    comp_id, comps = _components(open_mask, total, N)
    if len(comps) > 1:
        main_c = max(range(len(comps)), key=lambda c: len(comps[c]))
        parent = [-1] * total
        q = deque()
        for v in comps[main_c]:
            parent[v] = v
            q.append(v)
        merged = [False] * len(comps)
        merged[main_c] = True
        while q:
            u = q.popleft()
            for nb in _neighbor_indices(u, N):
                if parent[nb] == -1:
                    parent[nb] = u
                    q.append(nb)
                    if open_mask[nb] and not merged[comp_id[nb]]:
                        cid = comp_id[nb]
                        merged[cid] = True
                        cur = nb
                        while parent[cur] != cur:
                            if not open_mask[cur]:
                                open_mask[cur] = True
                            cur = parent[cur]
        blocked = set(i for i in range(total) if not open_mask[i])

    open_vertices = [i for i in range(total) if open_mask[i]]

    # If requested num_pipes exceeds currently open vertices, unblock random
    # blocked cells until there are at least requested_K open vertices (or all open).
    if requested_K > len(open_vertices):
        blocked_list = [i for i in range(total) if not open_mask[i]]
        rng.shuffle(blocked_list)
        for b in blocked_list:
            if len(open_vertices) >= requested_K:
                break
            if not open_mask[b]:
                open_mask[b] = True
                open_vertices.append(b)
        blocked = set(i for i in range(total) if not open_mask[i])

    actual_K = min(requested_K, len(open_vertices))
    if actual_K == 0:
        actual_K = 1

    occupied = set()
    pipes = []
    path_edges_list = []

    def is_perimeter(v):
        x = v // (N * N)
        y = (v % (N * N)) // N
        z = v % N
        return x == 0 or x == N - 1 or y == 0 or y == N - 1 or z == 0 or z == N - 1

    # If many pipes are requested relative to open vertices, use zero-length
    # pipes to guarantee a feasible vertex-disjoint assignment.
    if actual_K > len(open_vertices) // 2:
        selected = rng.sample(open_vertices, actual_K) if actual_K < len(open_vertices) else open_vertices[:]
        pipes = [[v, v] for v in selected]
        path_edges_list = [[] for _ in range(actual_K)]
        for v in selected:
            occupied.add(v)
    else:
        for _ in range(actual_K):
            path = None
            chosen_pair = None
            avail = [v for v in open_vertices if v not in occupied]
            if len(avail) < 2:
                if len(avail) >= 1:
                    s = g = rng.choice(avail)
                    pipes.append([s, g])
                    path_edges_list.append([])
                    occupied.add(s)
                else:
                    break
                continue
            perim_avail = [v for v in avail if is_perimeter(v)]
            candidates = perim_avail if len(perim_avail) >= 2 else avail
            for _attempt in range(5):
                if len(candidates) < 2:
                    break
                s, g = rng.sample(candidates, 2)
                path = _shortest_path(s, g, open_mask, occupied, N)
                if path is not None:
                    chosen_pair = (s, g)
                    break
            if path is not None:
                pipes.append([chosen_pair[0], chosen_pair[1]])
                for u, v in path:
                    occupied.add(u)
                    occupied.add(v)
                path_edges_list.append(path)
            else:
                if len(candidates) >= 1:
                    s = g = rng.choice(candidates)
                else:
                    s = g = rng.choice(avail)
                pipes.append([s, g])
                path_edges_list.append([])
                occupied.add(s)

    actual_K = len(pipes)

    edges = []
    for v in open_vertices:
        for w in _neighbor_indices(v, N):
            if w > v and open_mask[w]:
                edges.append([v, w])
    edges.sort(key=lambda e: (e[0], e[1]))

    witness = {}
    for k in range(actual_K):
        for u, v in edges:
            witness[f"x_{k}_{u}_{v}"] = 0
            witness[f"x_{k}_{v}_{u}"] = 0
        for v in open_vertices:
            witness[f"y_{k}_{v}"] = 0
    for k, path in enumerate(path_edges_list):
        if path:
            for u, v in path:
                witness[f"x_{k}_{u}_{v}"] = 1
                witness[f"y_{k}_{u}"] = 1
                witness[f"y_{k}_{v}"] = 1
        else:
            start, goal = pipes[k]
            if start == goal:
                witness[f"y_{k}_{start}"] = 1

    return {
        "grid_size": N,
        "blocked": sorted(list(blocked)),
        "pipes": pipes,
        "edges": edges,
        "K": actual_K,
        "feasibility_witness": witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model("pipe_routing_core")
    N = data["grid_size"]
    K = data["K"] if "K" in data else len(data["pipes"])
    edges = data["edges"]
    total = N * N * N

    blocked_set = set(data["blocked"])
    open_vertices = [v for v in range(total) if v not in blocked_set]

    x = {}
    y = {}
    for k in range(K):
        for v in open_vertices:
            y[(k, v)] = model.addVar(name=f"y_{k}_{v}", vtype="B", lb=0, ub=1)
        for u, v in edges:
            x[(k, u, v)] = model.addVar(name=f"x_{k}_{u}_{v}", vtype="B", lb=0, ub=1)
            x[(k, v, u)] = model.addVar(name=f"x_{k}_{v}_{u}", vtype="B", lb=0, ub=1)

    out_neighbors = [[] for _ in range(total)]
    for u, v in edges:
        out_neighbors[u].append(v)
        out_neighbors[v].append(u)

    for k in range(K):
        start, goal = data["pipes"][k]
        if start == goal:
            model.addCons(y[(k, start)] == 1, name=f"zero_length_vertex_{k}_{start}")
            for v in open_vertices:
                if v != start:
                    model.addCons(y[(k, v)] == 0, name=f"zero_length_no_vertex_{k}_{v}")
            for w in out_neighbors[start]:
                model.addCons(x[(k, start, w)] == 0, name=f"zero_length_no_edge_out_{k}_{start}_{w}")
                model.addCons(x[(k, w, start)] == 0, name=f"zero_length_no_edge_in_{k}_{start}_{w}")

        for v in range(total):
            out_terms = [x[(k, v, w)] for w in out_neighbors[v]]
            in_terms = [x[(k, u, v)] for u in out_neighbors[v]]
            if start == goal:
                b = 0
            elif v == start:
                b = 1
            elif v == goal:
                b = -1
            else:
                b = 0
            if out_terms or in_terms or b != 0:
                expr = pyscipopt.quicksum(out_terms) - pyscipopt.quicksum(in_terms)
                model.addCons(expr == b, name=f"flow_conservation_{k}_{v}")

    for k in range(K):
        for u, v in edges:
            model.addCons(x[(k, u, v)] <= y[(k, u)], name=f"link_{k}_{u}_{v}_tail")
            model.addCons(x[(k, u, v)] <= y[(k, v)], name=f"link_{k}_{u}_{v}_head")
            model.addCons(x[(k, v, u)] <= y[(k, v)], name=f"link_{k}_{v}_{u}_tail")
            model.addCons(x[(k, v, u)] <= y[(k, u)], name=f"link_{k}_{v}_{u}_head")

    for v in open_vertices:
        terms = [y[(k, v)] for k in range(K)]
        if terms:
            model.addCons(pyscipopt.quicksum(terms) <= 1, name=f"vertex_capacity_{v}")

    model.setObjective(pyscipopt.quicksum(x.values()), sense="minimize")
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    K = len(data["pipes"])
    routes = []
    for k in range(K):
        start, goal = data["pipes"][k]
        route = []
        current = start
        seen = set()
        while current != goal and current not in seen:
            seen.add(current)
            next_v = None
            for w in _neighbor_indices(current, data["grid_size"]):
                if values.get(f"x_{k}_{current}_{w}", 0) > 0.5:
                    next_v = w
                    break
            if next_v is None:
                break
            route.append([current, next_v])
            current = next_v
        routes.append(route)
    return {"routes": routes}


def model_from_solution(data: dict, solution: dict) -> dict:
    K = len(data["pipes"])
    edges = data["edges"]
    total = data["grid_size"] ** 3
    blocked_set = set(data["blocked"])
    open_vertices = [v for v in range(total) if v not in blocked_set]

    route_sets = []
    used_vertices_per_pipe = []
    for k in range(K):
        start, goal = data["pipes"][k]
        directed = set()
        used_vertices = set()
        for u, v in solution["routes"][k]:
            directed.add((u, v))
            used_vertices.add(u)
            used_vertices.add(v)
        if start == goal:
            used_vertices.add(start)
        route_sets.append(directed)
        used_vertices_per_pipe.append(used_vertices)

    result = {}
    for k in range(K):
        for u, v in edges:
            result[f"x_{k}_{u}_{v}"] = 1 if (u, v) in route_sets[k] else 0
            result[f"x_{k}_{v}_{u}"] = 1 if (v, u) in route_sets[k] else 0
        for v in open_vertices:
            result[f"y_{k}_{v}"] = 1 if v in used_vertices_per_pipe[k] else 0
    return result
