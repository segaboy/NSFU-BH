# SPDX-License-Identifier: Apache-2.0
"""Style points: what a race pays for how it was driven, the vinyls that points unlock, and the stars for a car's looks.

The tables come from the player's own game data. How they are stored and what they mean follows Michael Malura's
re-nfsu, engine/game/style_points.cpp, engine/assets/style_rewards.cpp and engine/game/car_reputation.cpp. See NOTICE.
What NSFU-BH does in another way is listed in docs/style.md. src/style.h has the rules for the guest. Points below has
them once more in floating point, for the tests.
"""
import json
import math
from pathlib import Path
import struct

if __package__:
    from . import career as story, convert, skins
    from .convert import require
else:
    import career as story
    import convert
    import skins
    from convert import require

FILE = "style.json"
STEPS = 60                    # Each second.
CIRCUIT, DRAG, DRIFT, SPRINT = 1, 2, 4, 8
# The rows of the table that src/style.h knows. The others never come up in a race.
WALL, CHAIN, LONG, LONGEST, SLIDE, AIR, VICTORY, PURGE, TRAFFIC, LEAD, SECTION, LAP, RACE, MISS, DRAFT, TIME, START, WRECK, ENGINE = \
    2, 3, 4, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 22, 26, 27, 28, 29, 30
ITEMS, PRIZES, EVENTS = 31, 120, 128
FIELDS = "lasting", "kinds", "least", "pause", "limit", "cap", "rate", "top", "climb", "most"
STRONGEST = {WALL: 100, TIME: 300}  # Every other item has a strength of one at most.
MOST = 400_000                # Points that an item pays at once, and in a whole race.
FAST = 5150/256               # Metres in a second for a close pass, and half of what the original asks between the two cars.

# What counts for the stars: the game's price category of each kind of looks, in the order of the career's prices, and
# the sums that its three levels belong to. Bits 0, 1 and 2 stand for two, four and five stars. A fourth level is only
# a prize. A wide body counts as both bumpers and the skirts, and vinyls and decals are worth nothing in the original.
LOOKS = tuple(zip((*story.COATS, *story.LOOKS), (7, 7, 7, 7, 6, 7, 4, 4, 7, 6, 7, 6, 7), strict=True))

LEVELS = 4

ITEM = struct.Struct("<4i2h2B2b")
PRIZE = struct.Struct("<I16s")
HEAD, TAIL = struct.Struct("<4sI"), struct.Struct(f"<5H{LEVELS*len(LOOKS)}H{EVENTS}s2x")
BYTES = HEAD.size+ITEM.size*ITEMS+PRIZE.size*PRIZES+TAIL.size
# The names of the original for the groups of skins.py that have levels.
GROUPS = ("TEAR", "TEARHOODS", "STRIPES", "STRIPESHOOD", "SPLASH", "MODERN", "MODERNHOOD", "FLAMES", "FLAMESHOOD",
          "LIGHTNING", "LIGHTNINGHOODS", "FLAGS", "TRIBAL", "TRIBALHOOD", "WILD")


# --------------------------------------------------------------- game data

def key(name):
    return convert.solid_key(name.encode("ascii"))


def rows(raw, tag, size, first):
    """The rows of a table. first tells where they begin from the bounds of its chunk."""
    for found, start, end in convert.chunks(raw):
        if found == tag:
            start = first(start, end)
            return [raw[at:at+size] for at in range(start, end-size+1, size)]
    return []


def items(raw):
    """What each item pays, from an unpacked GLOBALB.BUN."""
    found = rows(raw, 0x34a07, 0x20, lambda start, end: (start+15)//16*16)
    require(len(found) >= ITEMS, "no style points in this game data")
    return [dict(zip(FIELDS, (bool(row[6]), row[7], *struct.unpack_from("<5f3b", row, 8)))) for row in found[:ITEMS]]


def thresholds(raw):
    """The points that unlock something, by its kind and key. The first row for the same thing decides."""
    found = {}
    for row in rows(raw, 0x34a08, 0x20, lambda start, end: start+(end-start) % 0x20):
        points, kind, value = struct.unpack_from("<iH2xI", row)
        found[kind, value] = min(points, found.get((kind, value), points))
    return found


def unlocked(found, car, group, level, part):
    """The points for a vinyl of a group and level whose key is part, or None if points never unlock it."""
    if group < len(GROUPS):
        return found.get((0, key(f"{GROUPS[group]}{level}")))
    if skins.GROUPS[group] == "BODY":
        return next((found.get((2, key(f"ALLCARS_BODY_{i}"))) for i in range(1, 6) if part == key(f"{car}_BODY_{i}")), None)
    return found.get((2, part))


def stars(worth):
    """The points for one to five stars, from those of the three levels of each kind of looks that one can buy."""
    low, middle, high = (sum(levels[i] for (_, bits), levels in zip(LOOKS, worth, strict=True) if bits >> i & 1) for i in range(3))
    return [(low+1)//2, low, low+(middle-low+1)//2, middle, high]


def read(data):
    """The tables of the PC game in the given folder."""
    data = Path(data).resolve(strict=True)
    front, shared = (convert.unpack((data/name).resolve(strict=True).read_bytes()) for name in ("FrontEnd/FrontB.lzc", "Global/GLOBALB.BUN"))
    worth = {}
    for tag, start, end in convert.chunks(front, recursive=True):
        if tag == 0x34a01:
            worth.update({row[0]: list(row[4:4+LEVELS]) for row in struct.iter_unpack("<8i", front[start:end-(end-start) % 32])})
    require({category for category, _ in LOOKS} <= set(worth), "no points for looks in this game data")
    table = dict(items=items(shared), worth=[worth[category] for category, _ in LOOKS])
    check(table)
    return table


def check(table):
    """Refuse a table that the guest cannot hold."""
    require(len(table["items"]) == ITEMS and len(table["worth"]) == len(LOOKS), "an incomplete table of style points")
    for i, item in enumerate(table["items"]):
        where = f"style points, item {i}"
        numbers = [item[name] for name in ("least", "pause", "limit", "cap", "rate")]
        require(all(map(math.isfinite, numbers)) and all(abs(n) < MOST for n in numbers), f"{where}: an unknown number")
        require(0 <= item["pause"] < 500 and item["least"] >= 0, f"{where}: times")
        require(0 < item["top"] < 100 and 0 <= item["climb"] < 100 and -1 <= item["most"] < 30_000, f"{where}: levels")
        levels = max(1, item["top"]+item["climb"]-1)
        require(abs(item["rate"])*STRONGEST.get(i, 1)*levels <= MOST, f"{where} pays too much")
    asks = stars(table["worth"])
    require(all(len(row) == LEVELS and min(row) >= 0 for row in table["worth"]) and 0 < asks[0] and
            all(a < b for a, b in zip(asks, asks[1:])) and max(asks[-1], *map(max, table["worth"])) < 65536, "points for looks")


def write(package, data):
    """Put the tables of the PC game into a private v19 package. scripts/hub.py takes them from there."""
    table = read(data)
    (Path(package)/FILE).write_text(json.dumps(table, indent=1)+"\n", encoding="utf-8")
    return dict(items=sum(bool(item["kinds"]) for item in table["items"]), stars=stars(table["worth"]))


# -------------------------------------------------------------------- disc

def prizes(cars):
    """What points unlock on any of the cars, in the order of the points: how many, and its name."""
    found = {(row["points"], f"{skins.GROUPS[row['group']]} {row['level']}" if row["group"] < len(GROUPS) else row["name"])
             for car in cars.values() for row in car["vinyls"] if row.get("points")}
    require(len(found) <= PRIZES and all(len(name) < 16 for _, name in found), "too many prizes, or a long name")
    return sorted(found)


def prize(found, points, group=0):
    """The row that a vinyl waits for, counted from one. Zero is a free one, 254 a unique one that an event of the career
    has, and 255 one that never comes."""
    if points is None:
        return 254 if skins.GROUPS[group] == "UNIQUE" else 255
    return 1+sum(row[0] < points for row in found) if points else 0


def _surely(events, number, known):
    """Events that everyone has won who may start this one."""
    if number not in known:
        known[number] = set()  # Nothing is certain about a circle of events.
        ways = [{need} | _surely(events, need, known) for need in events[number]["needs"]]
        known[number] = set.intersection(*ways) if ways and events[number]["any"] else set().union(*ways)
    return known[number]


def asked(career, table, offers):
    """The stars that each event asks for, by its number. offers has the levels that every car finds for each kind of looks
    Nobody waits for looks that a car cannot have, or that no event before this one has unlocked."""
    events, known, found = {event["id"]: event for event in career["events"]}, {}, {}
    _, _, by_look, by_coat, _ = story.unlocks(career)
    by = [by_coat[3*i:3*i+3] for i in range(len(story.COATS))]+[by_look[3*i:3*i+3] for i in range(len(story.LOOKS))]
    steps = stars(table["worth"])
    for number, event in events.items():
        if event.get("stars"):
            won = {0} | _surely(events, number, known)
            best = sum(max([worth for level, (worth, unlock) in enumerate(zip(levels, row), 1)
                            if level in have and (unlock == story.NEVER or unlock in won)], default=0)
                       for levels, row, have in zip(table["worth"], by, offers, strict=True))
            found[number] = min(event["stars"], sum(best >= step for step in steps))
    return found


def pack(table, found=(), wanted=()):
    """The StyleTable of src/style.h, with the prizes and with the stars of the career's events."""
    check(table)
    raw = HEAD.pack(b"NTS1", len(found))
    for i, item in enumerate(table["items"]):
        steps = STEPS if item["lasting"] else 1
        raw += ITEM.pack(*(round(4096*item[name]) for name in ("limit", "cap")), round(item["rate"]*(4096/STEPS if item["lasting"] else 16)),
                         int(item["least"]*steps+1e-6), int(item["pause"]*STEPS+1e-6), item["most"], item["kinds"] & 15,
                         item["lasting"], item["top"], item["climb"])
    raw += b"".join(PRIZE.pack(points, name.encode("ascii")) for points, name in found).ljust(PRIZE.size*PRIZES, b"\0")
    wanted = dict(wanted)
    return raw+TAIL.pack(*stars(table["worth"]), *(points for levels in table["worth"] for points in levels),
                         bytes(wanted.get(number, 0) for number in range(EVENTS)))


def unpack(raw):
    """What a disc has: its prizes, the points for each star and for the levels of all looks, and the stars that events ask for."""
    magic, count = HEAD.unpack_from(raw)
    require(magic == b"NTS1", "no style points at this place")
    at = HEAD.size+ITEM.size*ITEMS
    rows = [PRIZE.unpack_from(raw, at+i*PRIZE.size) for i in range(count)]
    *numbers, wanted = TAIL.unpack_from(raw, at+PRIZES*PRIZE.size)
    return dict(prizes=[(need, name.rstrip(b"\0").decode("ascii")) for need, name in rows], stars=numbers[:5],
                worth=[numbers[i:i+LEVELS] for i in range(5, len(numbers), LEVELS)], asked={i: count for i, count in enumerate(wanted) if count})


# ------------------------------------------------------------------- rules

def reputation(table, levels):
    """The stars of a car for the levels of its looks, as the original counts them."""
    _, low, _, middle, high = stars(table["worth"])
    worth = sum(row[level-1] for row, level in zip(table["worth"], levels, strict=True) if level)
    return min(5, 2*worth/low if worth < low else 2+2*(worth-low)/(middle-low) if worth < middle else 4+(worth-middle)/(high-middle))


class Points:
    """The rules of the original. update() takes a step of a race with the fields of StyleStep in src/style.h, and finish() the last one.

    What another car's slipstream is worth, and how close it passes, come with the step as draft and gaps.
    """
    def __init__(self, items, kind):
        self.items, self.kind = items, kind
        self.tally = [dict(state="ready", level=1, count=0, current=0., raw=0., total=0., strength=0., last=0, start=0) for _ in items]
        self.now, self.over, self.gate, self.lap, self.hit = 0, False, 0, 0, -1000
        self.clean = dict.fromkeys((SECTION, LAP, RACE), True)
        self.missing = self.touched = None
        self.marks, self.peak = 0, 0
        self.news = []

    @property
    def sum(self):
        return sum(int(t["total"]) for t in self.tally[1:])

    # The messages. News about an item that still waits only changes it.
    def note(self, i):
        points = int(self.tally[i]["current"])
        if points:
            entry = [i, points, self.tally[i]["level"], self.items[i]["lasting"], 0]
            at = next((at for at, old in enumerate(self.news) if old[0] == i), None)
            if at is not None:
                self.news[at] = entry
            elif len(self.news) < 10:
                self.news.insert(0 if points < 0 else len(self.news), entry)

    def shown(self):
        return next((entry for entry in self.news if not entry[3]), self.news[0] if self.news else None)

    def read(self):
        """The player has seen another picture, one of thirty in a second."""
        entry = self.shown()
        if entry:
            entry[4] += 1
            if entry[4] >= (15 if len(self.news) > 1 else 30):
                self.news.remove(entry)

    # One item. A lasting one is ready, running, valid and banked, any other only ready and banked.
    def more(self, i, seconds):
        item, t = self.items[i], self.tally[i]
        add = item["rate"]*t["strength"]*seconds
        value = t["level"]*add+t["current"]
        value = min(value, item["cap"]) if item["cap"] > 0 else max(value, item["cap"]) if item["cap"] < 0 else value
        t["raw"] += min(add, value)
        return value

    def bank(self, t):
        t["total"] += t["current"]
        t["state"] = "banked"

    def again(self, i):
        item, t = self.items[i], self.tally[i]
        if t["state"] == "banked":
            t["count"] += 1
            if t["level"] < item["top"]:
                t["level"] += item["climb"]
        t.update(state="ready", current=0., raw=0.)

    def trigger(self, i, strength=1.):
        item, t = self.items[i], self.tally[i]
        if not item["kinds"] & self.kind or 0 <= item["most"] <= t["count"] or t["state"] == "banked":
            return
        t.update(strength=strength, last=self.now)
        if item["lasting"]:
            if t["state"] == "ready":
                t.update(state="running", start=self.now)
            return
        value = self.more(i, 1)
        if value < item["limit"] if item["rate"] < 0 else value > item["limit"]:
            t["current"] = value
            self.bank(t)

    def tick(self):
        for i, (item, t) in enumerate(zip(self.items, self.tally)):
            if t["state"] in ("valid", "banked"):
                self.note(i)
            if t["state"] == "banked":
                self.again(i)
            since = self.now-t["last"]
            if since > int(item["pause"]*STEPS+1e-6):
                if t["state"] == "valid":
                    self.bank(t)
                elif t["state"] == "running":
                    self.again(i)
            if t["state"] in ("running", "valid") and since < 2:
                t["current"] = self.more(i, 1/STEPS)
            if t["state"] == "running" and self.now-t["start"] > int(item["least"]*STEPS+1e-6) and \
                    (t["raw"] > item["limit"] if item["rate"] > 0 else t["raw"] < item["limit"]):
                t["count"] += 1
                t["state"] = "valid"

    # What happens in the race.
    def part(self, i):
        if self.clean[i]:
            self.trigger(i)
        else:
            self.tally[i]["level"] = 1
        self.clean[i] = True

    def parts(self, f):
        if f["gate"] > self.gate:
            self.gate = f["gate"]
            self.part(SECTION)
        if f["lap"] > self.lap:
            self.lap = f["lap"]
            self.part(LAP)
            if f["place"] == 1:
                self.trigger(LEAD)
            else:
                self.tally[LEAD]["level"] = 1

    def hits(self, f):
        force, car, traffic = (force_of(f[name])/256 for name in ("hit", "car_hit", "traffic_hit"))
        if force < 5:
            return
        if force > 10:
            self.clean = dict.fromkeys(self.clean, False)
        if car >= 5:
            if traffic >= 5:
                self.trigger(TRAFFIC, min(traffic/40, 1))
            self.tally[MISS]["level"] = 1
        self.hit = self.now

    def fly(self, f):
        """Time in the air. Who has to be put back on the road gets nothing for it."""
        if f["back"] and self.tally[AIR]["state"] in ("running", "valid"):
            self.again(AIR)
            self.news = [entry for entry in self.news if entry[0] != AIR]
        elif f["air"] > 75 and (self.tally[AIR]["state"] == "valid" or self.now-self.hit > 30):
            self.trigger(AIR)

    def passing(self, f):
        """gaps has the distance to each other car in metres, and how fast it goes by."""
        gaps = f["gaps"]
        if self.touched is not None and gaps[self.touched][0] > 1.875:
            self.touched = None
        if f["back"] or f["speed"]/256 <= FAST or self.now-self.hit <= 30:
            self.missing = None
        elif self.missing is None:
            self.missing = next((i for i, (gap, speed) in enumerate(gaps) if i != self.touched and 0 < gap < 1.5 and speed > FAST), None)
        else:
            gap = gaps[self.missing][0]
            if gap > 1.875:
                self.trigger(MISS)
            elif gap <= 0:
                self.touched = self.missing
            else:
                return
            self.missing = None

    def drift(self, f):
        slip = f["slip"]/256
        if not f["valid"]:
            self.marks, self.peak = 0, 0
            self.tally[CHAIN]["level"] = 1
        else:
            if self.marks <= LONGEST-LONG and f["chain"] > self.items[LONG+self.marks]["least"]:
                self.trigger(LONG+self.marks)
                self.marks += 1
            if not self.peak or (slip*self.peak > 0 and abs(slip) > abs(self.peak)):
                self.peak = slip
        force = force_of(f["hit"])/256
        if force > 5:
            self.clean = dict.fromkeys(self.clean, False)
            if not f["car_hit"]:
                self.trigger(WALL, min(force, 100))
        # Two thirds of .4 rad, and of what is left of it after a division by 1.5.
        if f["valid"] and f["gaining"] and slip*self.peak < 0 and abs(slip) > math.degrees(.4/1.5)*2/3:
            if abs(self.peak) > math.degrees(.4)*2/3 and f["speed"]/256 > 17.8811:
                self.trigger(CHAIN)
            self.peak = slip

    def update(self, f):
        if self.over:
            return
        self.now += 1
        if f["live"]:
            speed, slip = f["speed"]/256, abs(f["slip"])/256
            self.hits(f)
            self.parts(f)
            if slip > 5 and speed > 25 and not f["air"]:
                self.trigger(SLIDE, min(speed*math.radians(slip)/20, 1))
            self.fly(f)
            self.passing(f)
            if f["racers"] > 1 and 1 < f["time"]/STEPS < 1.5 and f["place"] == 1:
                self.trigger(START)
            if speed > 20 and f["draft"] > .25:
                self.trigger(DRAFT, min(f["draft"], .9))
            if self.kind == DRIFT:
                self.drift(f)
        elif f["purge"]:
            self.trigger(PURGE)
        self.tick()

    def finish(self, f, laps, limit, lost):
        """laps are all of the race, limit is the time that a race against the clock allows, lost is WRECK, ENGINE or zero."""
        self.over = True
        self.now += 1
        self.parts(f)
        if not lost and self.clean[RACE] and f["lap"] >= laps:
            self.trigger(RACE)
        if f["racers"] > 1 or self.kind == DRIFT:
            if not lost and f["place"] == 1:
                self.trigger(VICTORY)
        elif not lost and f["time"] < limit:
            self.trigger(TIME, min((limit-f["time"])/STEPS, 300))
        if lost and self.sum > 0:
            self.tally[lost].update(current=-self.sum, total=-self.sum, state="banked")
        for i, t in enumerate(self.tally):
            if t["state"] == "valid":
                self.bank(t)
            if t["state"] == "banked":
                self.note(i)
            self.again(i)


def force_of(hit):
    """What the original makes of a hit that changes the speed of the car so much, both in 1/256."""
    return hit*494 >> 8


def draft(ahead, across, speed, side):
    """How much a car shelters whoever is behind it, from zero to one. The place is in metres, seen from there."""
    far, fast = math.hypot(ahead, across), math.hypot(speed, side)
    if fast < 1 or not 0 < far <= 60:
        return 0.
    cone = ((ahead*speed+across*side)/(far*fast)-.95)/.05
    reach = (10+(min(fast, 150)-5)*50/145 if fast > 5 else (fast-1)*2.5)*cone
    if cone <= 0 or far >= reach:
        return 0.
    steps, at = (1, .9, .75, .55, .3, 0), 5*far/reach
    return steps[int(at)]+(steps[int(at)+1]-steps[int(at)])*(at-int(at))
