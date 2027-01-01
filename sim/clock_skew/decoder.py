"""Grade the actual decoder D pins in the clocked skew transient."""
from bisect import bisect_left

from sim.clock_skew import bench


def grade(walk, crossings):
    """Return the smallest observed D-to-CK interval and any capture errors."""
    codes = [walk[0], *walk]
    clocks = crossings.get("ck", [])
    bins = {}
    for time, _ in clocks:
        index = int((time - bench.EDGE0) // bench.PERIOD)
        bins.setdefault(index, []).append(time)

    # The drivers retime each capture one edge later, so the last scored gate
    # launch needs a buffered edge after the last decoder capture.
    for index in range(len(codes) + 1):
        edges = bins.get(index, [])
        if len(edges) != 1 or edges[0] >= bench.edge(index) + bench.PERIOD / 2:
            return None, [f"ck: expected one buffered rising edge in window {index}"]
    samples = [(bins[index][0], bench.enables(code)) for index, code in enumerate(codes)]

    margin, problems = None, []
    for group in bench.GROUPS:
        events = crossings.get(f"d{group}")
        if not events:
            problems.append(f"d{group}: no observed transitions")
            continue
        times, directions = zip(*events)
        for index, (clock, levels) in enumerate(samples):
            prior = bisect_left(times, clock) - 1
            # Before the first crossing, the level is the opposite of its
            # destination. The walk's full-scale changes exercise both levels.
            high = directions[prior] == "rise" if prior >= 0 else directions[0] == "fall"
            if high != levels[group] or (prior + 1 < len(times) and times[prior + 1] == clock):
                problems.append(f"d{group}: wrong level at capture {index} (code {codes[index]})")
            if prior >= 0:
                interval = clock - times[prior]
                margin = interval if margin is None else min(margin, interval)
    return margin, problems
