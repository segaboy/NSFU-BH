# SPDX-License-Identifier: Apache-2.0
"""Find where the road of a course throws a car into the air.

convert.py reads the height of the ground every 8 m. That is enough for hills, but a ramp ends somewhere in between, and behind
it the road can be gone. So this follows the ground along the course in steps of a metre. Where the ground ends or falls away so
fast that a car flies on for a while, the course gets a jump: where its ramp begins, the sector at whose start the road ends, the
one at whose start it goes on, and how steep the last metres are. Without a gap the second and the third number are the same.
src/flight.h has the other half of the rules.

As a program it prints what it finds on the courses of the PC game: where, how steep, how long the gap is, and how far a car at FAST flies.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path

SECTOR = 8                   # Metres from one row of the road table to the next.
SIDES = (0, 1.5, -1.5, 3, -3, 4.5, -4.5)  # Beside the middle. Where a road is gone, there is nothing at any of these.
OFF = .5                     # How far the ground may leave its own way within a metre. A kerb is lower.
SLIT = 3                     # Metres without ground that are only a slit between two polygons.
LONGEST, DEEP = 64, 4.5      # A gap ends within so many metres, and not so far below its edge. There lies another street.
GRAVITY = 9.81
FAST, FLIGHT = 45, .6        # At so many m/s a car has to fly for so many seconds. The springs take anything less.
SLOW, SILL = 33, .3          # With that speed it has to reach the other side, and the wheels climb so much of an edge.
RAMP, LONG = .03, 48         # From this slope on the road before the edge belongs to the ramp, and no more metres than that.
MOST, APART = 12, 6          # So many jumps in a course, and so many sectors of road between two of them.


def _closest(heights, level, reach):
    """The height that is closest to a level, if there is one within reach."""
    found = min(heights, key=lambda h: abs(h-level), default=None)
    return found if found is not None and abs(found-level) <= reach else None


def follow(ground, line, closed):
    """The height of the road at each metre, and None where it is gone.

    ground(metre, aside) gives all heights there. line has the height that convert.py found at the start of each sector."""
    count = SECTOR*len(line)
    found = [None]*count

    def below(metre, level, reach):
        for aside in SIDES:
            height = _closest(ground(metre % count, aside), level, reach)
            if height is not None:
                return height
        return None

    def solid(metre, height):
        """Whether the road goes on from here."""
        for more in range(1, SECTOR+1):
            if metre+more >= count and not closed:
                break
            height = below(metre+more, height, OFF)
            if height is None:
                return False
        return True

    def resume(metre, level):
        """The other side of a gap, and where it has no other side, the next place where convert.py found the road."""
        for there in range(metre, min(count, metre+LONGEST)):
            for aside in SIDES:
                for height in sorted(ground(there, aside), reverse=True):
                    if level-DEEP <= height <= level+2 and solid(there, height):
                        return there, height
        for there in range(metre, count):
            a, b = line[there//SECTOR], line[(there//SECTOR+1) % len(line)]
            height = below(there, a+(b-a)*(there % SECTOR)/SECTOR, 1)
            if height is not None:
                return there, height
        return count, None

    metre, height = resume(0, line[0])
    while metre < count:
        found[metre] = height
        past = [h for h in found[max(0, metre-3):metre+1] if h is not None]
        slope = (past[-1]-past[0])/(len(past)-1) if len(past) > 1 else 0
        for more in range(1, SLIT+1):
            if metre+more >= count:
                return found
            ahead = below(metre+more, height+slope*more, OFF+.1*more)
            if ahead is not None:
                for between in range(1, more):
                    found[metre+between] = height+(ahead-height)*between/more
                metre, height = metre+more, ahead
                break
        else:
            metre, height = resume(metre+1, height)
    return found


def flight(road, metre, slope, speed):
    """How many metres a car flies that leaves the road here, and how far it is below the road where it meets it again."""
    far = 1
    while far < 400:
        height = road[metre]+slope*far-GRAVITY/2*(far/speed)**2
        there = road[(metre+far) % len(road)]
        if there is not None and height <= there:
            return far, there-height
        far += 1
    return far, 0


def places(ground, line, race=None):
    """The height of the road at each metre, and every place where a car at FAST leaves it, the longest flight first.

    Each has its metre, how steep the last ones in front of it are, how far that car flies, how many metres without a road there are,
    where the ramp begins, its row of course_jumps, and the reason why it is no jump of the course, or None."""
    road, (first, last) = follow(ground, line, race is None), race or (0, len(line))
    steep = [None]*3+[None if None in road[i-3:i+1] else (road[i]-road[i-3])/3 for i in range(3, len(road))]
    found, metre = [], SECTOR*first
    while metre < SECTOR*last:
        slope = steep[metre]
        if slope is None or flight(road, metre, slope, FAST)[0] < FAST*FLIGHT:
            metre += 1
            continue
        # The best place to leave the road is where the ramp ends.
        ends = [m for m in range(metre, min(metre+12, len(road))) if steep[m] is not None]
        edge = max(ends, key=lambda m: flight(road, m, steep[m], FAST)[0])
        far = flight(road, edge, steep[edge], FAST)[0]
        gap = next((i for i in range(1, LONGEST+2) if road[(edge+i) % len(road)] is not None), LONGEST+1)
        metre = edge+max(far, gap)
        begin = edge
        while begin > max(0, edge-LONG) and steep[begin] is not None and steep[begin] >= RAMP:
            begin -= 1
        found.append(dict(metre=edge, slope=steep[edge], far=far, gap=gap-1 if gap > 1 else 0, begin=begin))
    found.sort(key=lambda place: -place["far"])
    jumps = []
    for place in found:
        edge = round(place["metre"]/SECTOR)
        land = edge if not place["gap"] else -(-(place["metre"]+place["gap"]+1)//SECTOR)
        ramp = min(edge-1, place["begin"]//SECTOR)
        reach, short = flight(road, place["metre"], place["slope"], SLOW)
        reason = None
        if ramp <= first or land >= last-1:
            reason = "at the line"
        elif place["gap"] and (short > SILL or reach <= place["gap"]):
            reason = "nobody gets across"
        elif len(jumps) == MOST or any(ramp < there+APART and begun < land+APART for begun, _, there, _ in jumps):
            reason = "too close to another one"
        place.update(row=[ramp, edge, land, round(100*SECTOR*place["slope"])], reason=reason)
        if not reason:
            jumps.append(place["row"])
    return road, found


def find(ground, line, race=None):
    """All jumps of a course, its heights with the ramps as they are, and the places that are none.

    A circuit ends where it begins. Of any other street, race has the first sector and the one behind the last."""
    road, found = places(ground, line, race)
    heights, jumps = list(line), []
    for place in found:
        if place["reason"]:
            continue
        _, edge, land, _ = place["row"]
        heights[edge] = road[place["metre"]]
        for sector in range(edge+1, land+1):
            there = road[sector*SECTOR % len(road)]
            if sector == land and there is not None:
                heights[land] = there
        for sector in range(edge+1, land):
            heights[sector] = heights[edge]+(heights[land]-heights[edge])*(sector-edge)/(land-edge)
        jumps.append(place["row"])
    return sorted(jumps), heights, [place for place in found if place["reason"]]


def facts(data, number):
    """What the road of a course has for cars that fly, in rounded numbers: its jumps, the places that are none, those that only lie
    beside the middle, and how steep it is elsewhere."""
    import convert
    from garage import local
    raw = convert.unpack(local(Path(data).resolve(strict=True), f"Tracks/TRACKB{convert.source(number)[0]}.lzc").read_bytes())
    meta = {}
    points, _, heights, _ = convert.survey(raw, number, meta)
    ground, lead = convert.underfoot(raw, points, meta)
    race = (lead, lead+meta["finish"]) if "seam" in meta else None
    line = heights[len(heights)-lead:]+heights[:len(heights)-lead]

    def told(road, place):
        there = road[(place["metre"]+place["far"]) % len(road)]
        row = dict(at=place["metre"]-SECTOR*lead, percent=round(100*place["slope"]), ramp=place["metre"]-place["begin"], gap=place["gap"],
                   flies=place["far"], lower=None if there is None else round(road[place["metre"]]-there, 1))
        return dict(row, reason=place["reason"]) if place["reason"] else row

    road, found = places(ground, line, race)
    beside = {}
    for aside in (-6, -4, 4, 6):
        other, more = places(lambda metre, way: ground(metre, aside+way), line, race)
        new = [told(other, place) for place in more if all(abs(place["metre"]-known["metre"]) > 3*SECTOR for known in found)]
        beside.update({aside: new} if new else {})
    near = {i for place in found if not place["reason"] for i in range(place["row"][0], place["row"][2]+1)}
    first, last = race or (0, len(line)-1)
    rises = [abs(line[i+1]-line[i])/SECTOR for i in range(first, last) if i not in near]
    return dict(course=number, metres=SECTOR*(last-first), jumps=[told(road, p) for p in found if not p["reason"]],
                left=[told(road, p) for p in found if p["reason"]], beside=beside,
                steep_sectors=sum(rise > convert.STEEP/100/SECTOR for rise in rises), steepest_percent=round(100*max(rises)))


def main():
    """Print the facts of each course as a line of JSON."""
    import convert
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="the folder of the PC game. Nothing is written there")
    parser.add_argument("--courses", nargs="+", type=int, metavar="NUMBER", help="only these. 1000 more is the other direction")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    streets = [number for number in convert.COURSES if convert.source(number)[0] not in (*convert.DRAGS, *convert.DRIFTS)]
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(partial(facts, args.data), args.courses or streets):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
