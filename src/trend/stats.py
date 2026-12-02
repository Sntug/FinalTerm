"""Small, dependency-free statistical routines; proportions use units 0..1."""
import math


def _count(x, n):
    if type(x) is not int or type(n) is not int or not 0 <= x <= n:
        raise ValueError("Expected integer counts 0 <= x <= n")


def ratio(x, n):
    _count(x, n)
    return x / n if n else None


def wilson(x, n):
    _count(x, n)
    if not n:
        return None, None
    z = 1.959963984540054
    p, den = x / n, 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, center - half), min(1.0, center + half)


def fisher_two_sided(x1, n1, x2, n2):
    """Probability ordering, fixed margins. Integer weights preserve exact ties."""
    _count(x1, n1)
    _count(x2, n2)
    if not n1 or not n2:
        return None
    total, positive = n1 + n2, x1 + x2
    lo, hi = max(0, n1 - (total - positive)), min(n1, positive)

    def weight(x):
        return math.comb(positive, x) * math.comb(total - positive, n1 - x)

    observed = weight(x1)
    numerator = sum(w for x in range(lo, hi + 1) if (w := weight(x)) <= observed)
    return min(1.0, numerator / math.comb(total, n1))


def benjamini_hochberg(values):
    if any(not math.isfinite(p) or not 0 <= p <= 1 for p in values):
        raise ValueError("BH requires finite p-values in [0,1]")
    order = sorted(range(len(values)), key=lambda i: (values[i], i))
    adjusted, running = [None] * len(values), 1.0
    for rank in range(len(order), 0, -1):
        index = order[rank - 1]
        running = min(running, values[index] * len(values) / rank)
        adjusted[index] = running
    return adjusted


def comparison_gate(before, after, policy):
    reasons = []
    for side, edition in (("before", before), ("after", after)):
        if not edition["selection_verified"]:
            reasons.append(side + ":selection_rule_not_verified")
        for field, threshold in (("text_count", "min_text_coverage"), ("nlp_count", "min_nlp_success")):
            coverage = ratio(edition[field], edition["selected_count"])
            if coverage is None or coverage + 1e-12 < policy[threshold]:
                reasons.append(side + ":" + field + "_below_threshold")
        if not edition["eligible_ids"]:
            reasons.append(side + ":empty_denominator")
    left = ratio(before["text_count"], before["selected_count"])
    right = ratio(after["text_count"], after["selected_count"])
    gap = None if left is None or right is None else 100 * abs(left - right)
    if gap is None or gap > policy["max_text_coverage_gap_pp"] + 1e-12:
        reasons.append("text_coverage_gap_exceeds_threshold")
    return not reasons, reasons, gap
