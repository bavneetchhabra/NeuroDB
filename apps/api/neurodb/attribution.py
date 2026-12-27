"""Exact path-dependent Shapley values for numeric, nonmissing features."""

from functools import lru_cache
from math import comb, isclose, isfinite
from .ranking import PAIR_FIELDS, single, margin


def explain(trees, covers, x, *, forest=False):
    """Enumerate all coalitions for a small feature set. Marginalize unknown splits using training cover."""
    x = tuple(map(single, x))
    n = len(x) if forest else len(PAIR_FIELDS)
    if len(x) != n or len(covers) != len(trees):
        raise ValueError("Incompatible model")
    values = [0.0] * (1 << n)
    for tree, cover in zip(trees, covers, strict=True):
        if len(tree) != len(cover) or not all(isfinite(a) and a > 0 for a in cover):
            raise ValueError("Invalid cover")

        @lru_cache(None)
        def visit(i, mask):
            f, t, a, b = tree[i]
            if a == -1:
                return t
            if mask & (1 << f):
                return visit(a if (x[f] <= t if forest else x[f] < t) else b, mask)
            return (visit(a, mask) * cover[a] + visit(b, mask) * cover[b]) / (
                cover[a] + cover[b]
            )

        for mask in range(1 << n):
            values[mask] += visit(0, mask)
        visit.cache_clear()
    contributions = [
        sum(
            (values[m | (1 << j)] - values[m]) / (n * comb(n - 1, m.bit_count()))
            for m in range(1 << n)
            if not m & (1 << j)
        )
        for j in range(n)
    ]
    output = values[-1] if forest else margin(trees, x)
    if not isclose(values[0] + sum(contributions), output, abs_tol=1e-7):
        raise ValueError("Additivity failed")
    return dict(base=values[0], values=list(x), effects=contributions, output=output)
