"""Forward circuit gates derived from re-nfsu by Michael Malura (Apache-2.0).

Changes for NSFU-BH: offline projection, Q24 gate fractions relative to a
rotated origin, explicit limits, and validation for the two-split board race.
"""
import struct


def project(pos, points, distances):
    """Route::project_near and sample_segment, using stored route distances."""
    nearest, along = float("inf"), 0.0
    for i, a in enumerate(points):
        edge = points[(i + 1) % len(points)] - a
        length2 = edge.real ** 2 + edge.imag ** 2
        rel = pos - a
        t = max(0, min(1, (rel.conjugate() * edge).real / length2)) if length2 else 0
        error = abs(rel - edge * t)
        if error < nearest:
            nearest = error
            along = distances[i] + (distances[i + 1] - distances[i]) * t
    return along


def race_gates(raw, chunks, solid_key, points, distances, meta):
    """Return the start-line offset for a closed course and record the two splits."""
    names = (b"ForwardStartLine", b"SplitTimeBoundary1", b"SplitTimeBoundary2")
    ids = {solid_key(name): name for name in names}
    length = distances[-1]
    if not (len(points) + 1 == len(distances) and 3 <= len(points) <= 65536 and 0 < length <= 32768):
        raise ValueError("invalid circuit for gate projection")
    marks = {}
    rows = 0
    for tag, start, stop in chunks(raw):
        if tag != 0x34146:
            continue
        start = (start + 15) & ~15
        if start > stop or (stop - start) % 48:
            raise ValueError("invalid TrackPositionMarker block")
        rows += (stop - start) // 48
        if rows > 4096:
            raise ValueError("too many TrackPositionMarker rows")
        for i in range(start, stop, 48):
            key, x, y = struct.unpack_from("<8xI4xff", raw, i)
            if key not in ids or ids[key] in marks:
                continue
            if not (abs(x) <= 4096 and abs(y) <= 4096):
                raise ValueError("track marker outside world")
            marks[ids[key]] = project(complex(x, y), points, distances) % length

    # Preserve the origin of synthetic paths with no marker table.
    if not rows:
        meta.update(marker_rows=0, projected_gates=0, start_m=0)
        return 0
    # Race::setup_boundaries uses a 5% fallback start and offsets of 33% and 66%.
    origin = marks.get(names[0], .05 * length)
    first, second = [round(((marks.get(n, origin + length * offset) - origin) % length)
                           / length * (1 << 24)) for n, offset in zip(names[1:], (.33, .66))]
    if not (0 < first < second < 1 << 24):
        raise ValueError("forward splits not ordered from the start line")
    meta.update(marker_rows=rows, projected_gates=len(marks), start_m=origin,
                split1_q24=first, split2_q24=second)
    return origin
