"""Read derived edge-specific uncertainty from a Quartus report_sdc file."""
import re


def clock(value):
    inverted = value.endswith(" (INVERTED)")
    return value.removesuffix(" (INVERTED)"), "fall" if inverted else "rise"


def uncertainty(path, launch, capture, kind):
    source, source_edge = clock(launch)
    target, target_edge = clock(capture)
    matches = []
    for line in path.read_text().splitlines():
        cols = [c.strip() for c in line.split(";")]
        if len(cols) < 9 or cols[1] != "set_clock_uncertainty":
            continue
        if cols[2] not in ("", "-" + kind):
            continue
        names = [re.fullmatch(r"\[get_clocks \{(.+)\}\]", cols[i]) for i in (4, 6)]
        if not all(names):
            raise ValueError(f"Unrecognized clock uncertainty entry: {line}")
        if (cols[3], names[0][1], cols[5], names[1][1]) == (
                "-" + source_edge + "_from", source, "-" + target_edge + "_to", target):
            matches.append(float(cols[7]))
    if len(matches) != 1:
        raise ValueError(f"Expected one {kind} uncertainty: {launch} -> {capture} in {path}")
    return matches[0]
