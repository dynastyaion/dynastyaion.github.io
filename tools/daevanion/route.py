"""Order a fixed Daevanion board build into a purchase route.

A build is the set of nodes a player wants on each board. A route is the order
to buy them in: every purchase must sit next to a node already owned on that
board (starting from the board's centre), and the route works through a list
of stages, e.g. "core stats, then skills, then passives, then the rest".

Each stage takes every build node that matches it. The cheapest way to connect
a stage's targets to what is already owned is found exactly (a node-weighted
Steiner tree, Dreyfus-Wagner) when the stage has few targets on a board, and
greedily otherwise. Inside a stage, targets are reached one at a time: the
cheapest path to the nearest target, then the target itself.

Nodes use the planner's format: [id, row, col, grade, type, cost, effects].
"""

import heapq

EXACT_LIMIT = 9  # targets per board per stage solved exactly (cost grows as 3^n)
OWNED = (-1, -1)  # stands for the owned set inside the Steiner search


def _neighbours(pos, p):
    r, c = p
    return [q for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)) if q in pos]


def _steiner(pos, owned, terms):
    """Cheapest set of new nodes joining terms to the owned set (node weights = cost)."""
    nodes = [p for p in pos if p not in owned]
    adj = {p: [q for q in _neighbours(pos, p) if q not in owned] for p in nodes}
    adj[OWNED] = []
    for p in nodes:
        if any(q in owned for q in _neighbours(pos, p)):
            adj[p].append(OWNED)
            adj[OWNED].append(p)
    w = {p: pos[p][5] for p in nodes}
    w[OWNED] = 0
    T = [OWNED] + list(terms)
    k = len(T)
    INF = float("inf")
    dp = [dict() for _ in range(1 << k)]
    back = [dict() for _ in range(1 << k)]
    for i, t in enumerate(T):
        dp[1 << i][t] = w[t]
    verts = list(adj)
    for mask in range(1, 1 << k):
        d = dp[mask]
        sub = (mask - 1) & mask
        while sub:
            other = mask ^ sub
            if sub < other:
                for v in verts:
                    a, b = dp[sub].get(v), dp[other].get(v)
                    if a is not None and b is not None and a + b - w[v] < d.get(v, INF):
                        d[v] = a + b - w[v]
                        back[mask][v] = ("merge", sub, other)
            sub = (sub - 1) & mask
        pq = [(c, v) for v, c in d.items()]
        heapq.heapify(pq)
        while pq:
            c, v = heapq.heappop(pq)
            if c > d.get(v, INF):
                continue
            for u in adj[v]:
                if c + w[u] < d.get(u, INF):
                    d[u] = c + w[u]
                    back[mask][u] = ("step", v)
                    heapq.heappush(pq, (d[u], u))
    full = (1 << k) - 1
    tree = set()

    def collect(mask, v):
        tree.add(v)
        b = back[mask].get(v)
        if b is None:
            return
        if b[0] == "merge":
            collect(b[1], v)
            collect(b[2], v)
        else:
            collect(mask, b[1])

    collect(full, min(dp[full], key=dp[full].get))
    tree.discard(OWNED)
    return tree


def _cheapest_paths(pos, have, allowed):
    dist = {p: 0 for p in have}
    prev = {}
    pq = [(0, p) for p in have]
    heapq.heapify(pq)
    while pq:
        c, p = heapq.heappop(pq)
        if c > dist.get(p, 1e9):
            continue
        for q in _neighbours(pos, p):
            if q in allowed and c + pos[q][5] < dist.get(q, 1e9):
                dist[q] = c + pos[q][5]
                prev[q] = p
                heapq.heappush(pq, (dist[q], q))
    return dist, prev


def _greedy(pos, owned, terms):
    """Connect terms one at a time, nearest first."""
    bought, have, left = set(), set(owned), set(terms)
    allowed = set(pos) - have
    while left:
        dist, prev = _cheapest_paths(pos, have, allowed)
        p = min((t for t in left if t in dist), key=lambda t: (dist[t], t))
        while p not in have:
            bought.add(p)
            have.add(p)
            allowed.discard(p)
            left.discard(p)
            p = prev[p]
    return bought


def _order(new, owned, pos, targets):
    """Purchase order for new nodes: each target via its cheapest path, then leftovers."""
    seq, have, left = [], set(owned), set(new)
    todo = [t for t in targets if t in left]
    while todo:
        dist, prev = _cheapest_paths(pos, have, left)
        t = min((t for t in todo if t in dist), key=lambda t: (dist[t], t))
        path = []
        while t not in have:
            path.append(t)
            t = prev[t]
        for p in reversed(path):
            seq.append(p)
            have.add(p)
            left.discard(p)
        todo = [x for x in todo if x in left]
    while left:
        p = min((p for p in left if any(q in have for q in _neighbours(pos, p))), key=lambda p: (pos[p][5], p))
        seq.append(p)
        have.add(p)
        left.discard(p)
    return seq


def solve(boards, builds, stages):
    """boards: list of node lists; builds: list of sets of node ids (one per board);
    stages: list of (name, match(node) -> bool).

    Returns (sequence, milestones): sequence entries are
    {"board", "id", "stage", "target", "cumulative"} like the planner's; milestones
    are {"name", "points", "count"} with the points at which every build node
    matching that stage is owned (connectors can complete a stage early)."""
    state = []
    for nodes, build in zip(boards, builds):
        pos = {(n[1], n[2]): n for n in nodes if n[0] in build}
        start = [p for p, n in pos.items() if n[4] == 0]
        if len(start) != 1:
            raise ValueError("a build must include its board's start node")
        state.append({"pos": pos, "owned": set(start)})
    sequence, total = [], 0
    owned_at = {}
    for si, (_, match) in enumerate(stages):
        for bi, b in enumerate(state):
            terms = [p for p, n in b["pos"].items() if match(n) and p not in b["owned"]]
            if not terms:
                continue
            solver = _steiner if len(terms) <= EXACT_LIMIT else _greedy
            new = solver(b["pos"], b["owned"], terms)
            for p in _order(new, b["owned"], b["pos"], terms):
                n = b["pos"][p]
                total += n[5]
                b["owned"].add(p)
                owned_at[(bi, n[0])] = total
                sequence.append({"board": bi, "id": n[0], "stage": si,
                                 "target": n[0] if match(n) else None, "cumulative": total})
    for bi, b in enumerate(state):  # build nodes no stage asked for
        rest = set(b["pos"]) - b["owned"]
        for p in _order(rest, b["owned"], b["pos"], []):
            n = b["pos"][p]
            total += n[5]
            b["owned"].add(p)
            owned_at[(bi, n[0])] = total
            sequence.append({"board": bi, "id": n[0], "stage": len(stages), "target": None, "cumulative": total})
    for i, e in enumerate(sequence):  # connectors point at the next target they lead to
        if e["target"] is None:
            nxt = next((f for f in sequence[i:] if f["stage"] == e["stage"] and f["board"] == e["board"]
                        and f["target"] is not None), None)
            e["target"] = nxt["target"] if nxt else e["id"]
    milestones = []
    for name, match in stages:
        hits = [(bi, n[0]) for bi, b in enumerate(state) for n in b["pos"].values() if match(n)]
        if hits:
            milestones.append({"name": name, "points": max(owned_at.get(h, 0) for h in hits), "count": len(hits)})
    check(boards, builds, sequence)
    return sequence, milestones


def check(boards, builds, sequence):
    """Raise if the route breaks a rule: adjacency, repeats, totals, or not ending at the build."""
    owned = [{n[0] for n in nodes if n[4] == 0} for nodes in boards]
    by_id = [{n[0]: n for n in nodes} for nodes in boards]
    total = 0
    for e in sequence:
        n = by_id[e["board"]][e["id"]]
        if e["id"] in owned[e["board"]]:
            raise AssertionError(f"node {e['id']} bought twice")
        if not any(abs(by_id[e["board"]][o][1] - n[1]) + abs(by_id[e["board"]][o][2] - n[2]) == 1
                   for o in owned[e["board"]]):
            raise AssertionError(f"node {e['id']} isn't next to an owned node")
        owned[e["board"]].add(e["id"])
        total += n[5]
        if total != e["cumulative"]:
            raise AssertionError("cumulative points don't add up")
    for got, want in zip(owned, builds):
        if got != set(want):
            raise AssertionError("route doesn't end with exactly the build")
