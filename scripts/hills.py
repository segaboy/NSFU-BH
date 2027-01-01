# SPDX-License-Identifier: Apache-2.0
"""Follow the road of a course over the ground of the PC game: how high it is at each metre, and where it is gone.

The ground is a heap of polygons. Under the line that a race follows there can be several of them, a bridge above and a street
below, and where the line runs over a strip between two lanes, there can be none for a while. So this looks at all heights along the
whole course and takes the way through them that leaves out the fewest metres and jumps the least from one level to another. That is
a shortest path. Where metres are left out, the road goes straight on.

Where a ramp leads up to such a place, and a car can reach the other side, the course has a gap to fly across. Everywhere else cars
only leave the road where it falls away below them. src/flight.h has the rules for that.

As a program it prints what it finds on the courses of the PC game: how steep they are, their gaps and how often a fast car flies.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path

SECTOR = 8                   # Metres from one row of the road table to the next.
SIDES = (0, 1.5, -1.5, 3, -3, 4.5, -4.5)  # Beside the middle. Where a road is gone, there is nothing at any of these.
WIDE = (6, -6, 8, -8, 10, -10, 12, -12)   # Only where nothing is closer.
SAME = .25                   # Two heights so close to each other are one.
# What the ways cost. A metre without the road costs 1.
STEP, STEEP, LEVEL = 2, .45, 20  # From one metre to the next the road climbs so much for nothing. A step costs this, and that for each metre more.
SLOPE, BRIDGE, SINK = .1, .3, 5  # Across a hole the first slope is free. Up to the second one each metre of height costs this, and beyond it LEVEL.
ASIDE, HIDDEN = .02, .03     # A metre beside the middle, and a surface with another one somewhere above it.
CLOSE, BELOW = 2, 10         # Cars stand on the higher one of two surfaces that are so close to each other. It costs that to be on the lower one.
ROUND = 400                  # On a circuit the search begins so many metres before the start line, and ends as far behind it.
# The gaps.
SHORTEST, LONGEST = 16, 64   # So many metres.
FOOT, RAMP = 4, .1           # Over its last metres the road in front of a gap climbs at least so much.
BEGIN, LONG = .03, 48        # From that slope on the road belongs to the ramp, and no more metres than that.
GRAVITY = 9.81
SLOW, SILL, HIGHER = 33, .3, 1  # With that speed a car has to reach the other side. The wheels climb so much of an edge. It is not higher than that.
AT_HAND = -4, 2              # Ground so far below and above the road would catch a car.
MOST, APART = 12, 6          # So many gaps in a course, and so many sectors of road between two of them.
FADE = 5                     # Over so many sectors the rows of the table move to the edge of a gap.
# What the program prints.
GRADES = 7, 10, 15, 20, 25, 30, 40
FAST = 40                    # Metres per second.


def _places(ground, metre):
    """The heights at a metre, each with what it costs to drive there."""
    found = []
    for sides in SIDES, WIDE:
        for aside in sides:
            heights = sorted(ground(metre, aside), reverse=True)
            for i, height in enumerate(heights):
                if all(abs(height-known) > SAME for known, _ in found):
                    covered = [h-height for h in heights[:i] if h-height > SAME]
                    price = BELOW if covered and covered[-1] <= CLOSE else HIDDEN if covered else 0
                    found.append((height, ASIDE*abs(aside)+price))
        if found:
            break
    return found


def _way(rise, metres):
    """What it costs to come from one height to another, without the metres that it leaves out."""
    rise = abs(rise)
    if metres == 1:
        return 0 if rise <= STEEP else STEP+LEVEL*(rise-STEEP)
    return SINK*max(0, rise-SLOPE*metres)+LEVEL*max(0, rise-BRIDGE*metres)


def _settle(way, stations):
    """Let each hole of the way begin and end where the ground does. Where the way goes down to another level, cars stay on the
    upper one as long as it goes on."""
    heights = dict(way)

    def onward(metre, level):
        """The height there that goes on from a level."""
        near = min((height for height, _ in stations[metre]), key=lambda height: abs(height-level), default=None)
        return near if near is not None and abs(near-level) <= STEEP else None

    for (here, height), (there, other) in zip(way, way[1:]):
        if there == here+1 or here not in heights or there not in heights:
            continue
        while here+1 != there:
            level = onward(here+1, heights[here])
            if level is None:
                break
            while abs(level-heights[there]) > BRIDGE*(there-here-1) and height > other and there+1 in heights:
                del heights[there]
                there += 1
            if abs(level-heights[there]) > BRIDGE*(there-here-1):
                break
            here += 1
            heights[here] = level
        while there-1 != here:
            level = onward(there-1, heights[there])
            if level is None or abs(level-heights[here]) > BRIDGE*(there-1-here):
                break
            there -= 1
            heights[there] = level
    return sorted(heights.items())


def follow(ground, metres, closed):
    """The height of the road at each metre, and whether it is there. ground(metre, aside) gives all heights at a place."""
    more = min(ROUND, metres) if closed else 0
    known = [_places(ground, metre) for metre in range(metres)]
    stations = [known[metre % metres] for metre in range(-more, metres+more)]
    # For each height at each metre the cheapest way that leads there, and where it comes from. least has the cheapest one that
    # ends at any height up to a metre, and leaves out the rest. No way that leaves out more metres than that is cheaper.
    best, least = [], []
    for i, station in enumerate(stations):
        row = []
        for height, price in station:
            cost, origin = i, None  # Nothing before it.
            for back in range(1, i+1):
                if least[i-back]+back-1 >= cost:
                    break
                for k, (other, _) in enumerate(stations[i-back]):
                    total = best[i-back][k][0]+back-1+_way(height-other, back)
                    if total < cost:
                        cost, origin = total, (i-back, k)
            row.append((cost+price, origin))
        best.append(row)
        least.append(min((least[-1] if least else 0)+1, *(cost for cost, _ in row), i+1))
    ends = [(best[i][k][0]+len(stations)-1-i, i, k) for i in range(len(stations)) for k in range(len(stations[i]))]
    if not ends:
        raise ValueError("no ground along the course")
    way, at = [], min(ends)[1:]
    while at:
        way.append((at[0], stations[at[0]][at[1]][0]))
        at = best[at[0]][at[1]][1]
    way = _settle(way[::-1], stations)
    road, solid = [way[0][1]]*way[0][0], [False]*way[0][0]
    for (here, height), (there, other) in zip(way, [*way[1:], (len(stations), way[-1][1])]):
        road += [height+(other-height)*i/(there-here) for i in range(there-here)]
        solid += [i == 0 for i in range(there-here)]
    return road[more:more+metres], solid[more:more+metres]


def flight(road, metre, slope, speed):
    """How many metres a car flies that leaves the road at a metre, and how far it is below the road where it meets it again."""
    far = 1
    while far < 400:
        height = road[metre]+slope*far-GRAVITY/2*(far/speed)**2
        there = road[(metre+far) % len(road)]
        if there is not None and height <= there:
            return far, there-height
        far += 1
    return far, 0


def _gap(road, ground, edge, land):
    """The ramp in front of a hole between two metres and why cars cannot fly across it, or None."""
    size, slope = land-edge-1, (road[edge]-road[max(0, edge-FOOT)])/FOOT
    begin = edge
    while begin > max(3, edge-LONG) and road[begin]-road[begin-3] >= 3*BEGIN:
        begin -= 1
    found = dict(metre=edge, land=land, gap=size, percent=round(100*slope), ramp=edge-begin, lower=round(road[edge]-road[land], 1))
    caught = sum(any(AT_HAND[0] < height-road[metre] < AT_HAND[1] for aside in (*SIDES, *WIDE) for height in ground(metre, aside))
                 for metre in range(edge+1, land))
    empty = [None if edge < metre < land else height for metre, height in enumerate(road)]
    far, short = flight(empty, edge, slope, SLOW)
    reason = ("too long" if size > LONGEST else "other ground there" if 4*caught > size else "no ramp" if slope < RAMP else
              "nobody gets across" if short > SILL or far <= size or road[land] > road[edge]+HIGHER else None)
    return found, reason


def _rows(road, pins):
    """The height at the start of each sector. pins has sectors that lie at another metre: the two edges of each gap."""
    count = len(road)//SECTOR
    heights = []
    for sector in range(count):
        near = min(pins, key=lambda pin: abs(pin-sector), default=None)
        metre = SECTOR*sector
        if near is not None and abs(near-sector) < FADE:
            metre += round((pins[near]-SECTOR*near)*(1-abs(near-sector)/FADE))
        if sector in pins:
            heights.append(road[metre])
        else:  # The middle one of five, so that a kerb does not count.
            heights.append(sorted(road[min(max(0, metre+i), len(road)-1)] for i in range(-2, 3))[2])
    return heights


def survey(ground, sectors, race=None):
    """The height at the start of each sector, the gaps as rows of course_jumps, and what else there is to know.

    Of an open street, race has the first sector and the one behind the last. A circuit ends where it begins."""
    road, solid = follow(ground, SECTOR*sectors, race is None)
    if 2*solid.count(True) < len(solid):
        raise ValueError("too little ground along the course")
    first, last = race or (0, sectors)
    gaps, pins, left = [], {}, []
    edges = [metre for metre in range(1, len(road)) if solid[metre-1] and not solid[metre]]
    for edge in (metre-1 for metre in edges):
        land = next((metre for metre in range(edge+1, len(road)) if solid[metre]), len(road))
        if land-edge-1 < SHORTEST or edge < SECTOR*first or edge >= SECTOR*last:
            continue
        if land == len(road):
            left.append(dict(metre=edge, land=land, gap=land-edge-1, reason="at the line"))
            continue
        found, reason = _gap(road, ground, edge, land)
        row = [(edge-found["ramp"])//SECTOR, round((edge+.5)/SECTOR), round((land-.5)/SECTOR)]
        row[0] = min(row[0], row[1]-1)
        if not reason and (row[0] <= first or row[2] >= last-1):
            reason = "at the line"
        if not reason and (len(gaps) == MOST or gaps and row[0] < gaps[-1]["row"][2]+APART):
            reason = "too close to another one"
        if reason:
            left.append(dict(found, reason=reason))
            continue
        gaps.append(dict(found, row=row))
        pins.update({row[1]: edge, row[2]: land})
    heights = _rows(road, pins)
    for gap in gaps:
        _, edge, land = gap["row"]
        for sector in range(edge+1, land):
            heights[sector] = heights[edge]+(heights[land]-heights[edge])*(sector-edge)/(land-edge)
    return heights, [gap["row"] for gap in gaps], dict(road=road, solid=solid, gaps=gaps, left=left)


def flights(road, gaps, first, last, speed=FAST):
    """Each time a car at a steady speed leaves the road: the metre, seconds, the most metres above it, and m/s when it lands."""
    found, metre = [], first
    empty = {m for gap in gaps for m in range(gap["metre"]+1, gap["land"])}
    slope = [(road[min(m+2, len(road)-1)]-road[max(0, m-2)])/4 for m in range(len(road))]
    while metre < last-1:
        ahead = metre+1
        if ahead not in empty and slope[ahead] >= slope[metre]-GRAVITY/speed**2:
            metre = ahead
            continue
        rise, height, high, begin = slope[metre]*speed, road[metre], 0, metre
        while metre < last-1:
            metre += 1
            rise -= GRAVITY/speed
            height += rise/speed
            high = max(high, height-road[metre])
            if metre not in empty and height <= road[metre]:
                break
        if high > .1:
            found.append((begin, round((metre-begin)/speed, 1), round(high, 1), round(slope[metre]*speed-rise, 1)))
    return found


def _told(number, heights, more, lead, first, last):
    """What there is to know about a course, in rounded numbers. Its metres count from the start line."""
    def place(row):
        return {key: value for key, value in dict(row, at=row["metre"]-SECTOR*lead).items() if key not in ("metre", "land", "row")}

    road, solid = more["road"], more["solid"]
    rises = [100*(heights[i+1]-heights[i])/SECTOR for i in range(first, last-1)]
    kinks = [abs(b-a) for a, b in zip(rises, rises[1:])]
    flown = flights(road, more["gaps"], SECTOR*first, SECTOR*last)
    steepest = max(range(len(rises)), key=lambda i: abs(rises[i]))
    levels = [[sum(low < abs(value) <= high for value in values)*100/len(values) for low, high in zip((-1, *GRADES), (*GRADES, 1e9))]
              for values in (rises, kinks)]
    return dict(course=number, metres=SECTOR*(last-first), climbs=round(max(heights[first:last])-min(heights[first:last])),
                lost=sum(not there for there in solid[SECTOR*first:SECTOR*last]),
                percent=[round(x, 1) for x in levels[0]], kinks=[round(x, 1) for x in levels[1]],
                steepest=[round(rises[steepest]), SECTOR*(first+steepest-lead)], gaps=[place(row) for row in more["gaps"]],
                left=[place(row) for row in more["left"]],
                flights=[len(flown), *(max((row[i] for row in flown), default=0) for i in (1, 2, 3))])


def picture(file, heights, more, lead, first, last):
    """The profile of a course, drawn four times as high as it is: the road, red where it has no ground, yellow where cars fly
    across a gap, and below it how steep each sector is. A line stands for every 100 m, a bright one for the start and the finish."""
    from PIL import Image, ImageDraw
    road, solid = more["road"], more["solid"]
    low, high = min(road), max(road)
    tall = round(4*(high-low))+40
    sheet = Image.new("RGB", (len(road), tall+170), (12, 14, 20))
    draw = ImageDraw.Draw(sheet)
    for metre in range(SECTOR*lead % 100, len(road), 100):
        draw.line((metre, 0, metre, tall+170), (36, 40, 52))
        draw.text((metre+3, tall+156), str(metre-SECTOR*lead), (150, 160, 180))
    for sector in first, last:
        draw.line((SECTOR*sector, 0, SECTOR*sector, tall+170), (170, 180, 200))
    across = {m for gap in more["gaps"] for m in range(gap["metre"]+1, gap["land"])}
    for metre, height in enumerate(road):
        y = tall-20-4*(height-low)
        color = (250, 220, 60) if metre in across else (120, 210, 130) if solid[metre] else (250, 70, 60)
        draw.line((metre, y, metre, y+3), color)
    for sector, (a, b) in enumerate(zip(heights, heights[1:])):
        rise = 100*(b-a)/SECTOR
        draw.rectangle((SECTOR*sector, tall+75-max(-70, min(70, max(0, 1.5*rise))), SECTOR*sector+6, tall+75-max(-70, min(0, 1.5*rise))),
                       (250, 120, 60) if abs(rise) > 20 else (110, 150, 220))
    sheet.save(file)


def facts(data, number, pictures=None):
    """What a course of the PC game has, for a line of JSON, and its picture."""
    try:
        from . import convert
        from .garage import local
    except ImportError:
        import convert
        from garage import local
    raw = convert.unpack(local(Path(data).resolve(strict=True), f"Tracks/TRACKB{convert.source(number)[0]}.lzc").read_bytes())
    meta = {}
    points = convert.course_line(raw, number, meta)
    ground, lead = convert.underfoot(convert.ground_grid(bytes(raw))[0], points, meta)
    first, last = race = (lead, lead+meta["finish"]) if "seam" in meta else (0, len(points))
    heights, _, more = survey(ground, len(points), race if "seam" in meta else None)
    if pictures:
        picture(Path(pictures)/f"{number}.png", heights, more, lead, first, last)
    return _told(number, heights, more, lead, first, last)


def main():
    """Print the facts of each course."""
    try:
        from . import convert
    except ImportError:
        import convert
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="the folder of the PC game. Nothing is written there")
    parser.add_argument("--courses", nargs="+", type=int, metavar="NUMBER", help="only these. 1000 more is the other direction")
    parser.add_argument("--pictures", type=Path, help="a new folder for a picture of each profile. Keep it private")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.pictures:
        args.pictures.mkdir()
    streets = [number for number in convert.COURSES if convert.source(number)[0] not in convert.DRAGS]
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(partial(facts, args.data, pictures=args.pictures), args.courses or streets):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
