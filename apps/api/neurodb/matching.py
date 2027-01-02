"""Polynomial assignment on one group of competing payments. No mapping is listed."""

from collections import defaultdict
from heapq import heappop, heappush


def exchange_groups(edges, check):
    """Strongly connected payments. Every alternative relinking stays inside one group."""
    reverse, order, seen = defaultdict(list), [], set()
    for root in edges:
        stack = [(root, iter(edges[root]))] if root not in seen else []
        seen.add(root)
        while stack:
            check()
            pid, peers = stack[-1]
            for peer in peers:
                reverse[peer].append(pid)
                if peer not in seen:
                    seen.add(peer)
                    stack.append((peer, iter(edges[peer])))
                    break
            else:
                order.append(pid)
                stack.pop()
    placed = set()
    for root in reversed(order):
        group, stack = [], [root]
        while stack:
            check()
            pid = stack.pop()
            if pid not in placed:
                placed.add(pid)
                group.append(pid)
                stack.extend(reverse[pid])
        if len(group) > 1:
            yield group


def assign(options, cost, check):
    """Give every payment a different order at minimum total cost, or return None.

    Shortest augmenting paths with dual prices. Costs are nonnegative integers,
    so the arithmetic is exact.
    """
    owner, links = {}, {}
    gain, price = dict.fromkeys(options, 0), defaultdict(int)
    for root in options:
        distance, via, heap, done = {}, {}, [], set()
        pid, base = root, 0
        while True:
            check()
            for oid in options[pid]:
                if oid not in done:
                    d = base + cost(pid, oid) - gain[pid] - price[oid]
                    if oid not in distance or d < distance[oid]:
                        distance[oid], via[oid] = d, pid
                        heappush(heap, (d, oid))
            while heap and heap[0][1] in done:
                heappop(heap)
            if not heap:
                return None
            base, free = heappop(heap)
            done.add(free)
            if free not in owner:
                break
            pid = owner[free]
        gain[root] += base
        for oid in done:
            if oid in owner:
                gain[owner[oid]] += base - distance[oid]
            price[oid] -= base - distance[oid]
        # Shift each payment on the path to the order that reached it.
        while free is not None:
            pid = via[free]
            previous = links.get(pid)
            owner[free], links[pid] = pid, free
            free = previous
    return links


def supported(options, links, check):
    """Keep a link only if some complete assignment uses it, given one assignment."""
    owner = {oid: pid for pid, oid in links.items()}
    edges = {
        pid: [owner[o] for o in opts if owner.get(o, pid) != pid]
        for pid, opts in options.items()
    }
    label = {}
    for i, group in enumerate(exchange_groups(edges, check)):
        label.update(dict.fromkeys(group, i))
    # A payment that can reach a free order can give up its current one.
    reverse = defaultdict(list)
    for pid, peers in edges.items():
        for peer in peers:
            reverse[peer].append(pid)
    flexible = set()
    stack = [p for p, opts in options.items() if any(o not in owner for o in opts)]
    while stack:
        check()
        pid = stack.pop()
        if pid not in flexible:
            flexible.add(pid)
            stack.extend(reverse[pid])

    def possible(pid, oid):
        peer = owner.get(oid)
        return (
            peer is None
            or peer == pid
            or peer in flexible
            or (pid in label and label[pid] == label.get(peer))
        )

    return {
        pid: [oid for oid in opts if possible(pid, oid)]
        for pid, opts in options.items()
    }
