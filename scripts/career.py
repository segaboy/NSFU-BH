# SPDX-License-Identifier: Apache-2.0
"""The career: events that open one another, their purses, and the parts and cars they unlock.

The events, prices and texts come from the player's own game data. How they are stored and what they
mean follows Michael Malura's re-nfsu, engine/assets/track_data.cpp and engine/game/career.cpp. See
NOTICE. Changed for NSFU-BH: magazines are left out, and the stars of the events belong to style.py. Some
events let the player keep one of several unique parts, which upstream does not have. For its first event the
game lends the player a car. loan.py finds what that one wears.
src/career.h has the rules for the guest. Career below has them once more, for the tests.
"""
import json
from pathlib import Path
import struct

if __package__:
    from . import convert, instruments, powertrain, presets
    from .chassis import UNIQUE, Levels
    from .convert import require
else:
    import convert
    import instruments
    import powertrain
    from chassis import UNIQUE, Levels
    from convert import require
    import presets

FILE = "career.json"
RECORD, LENT = 0x14c, 0xd0    # Bytes of an event, and where the first one names the car on loan.
SLOTS, STAGES, RIVALS, NEEDS, REWARDS = 128, 4, 3, 6, 5
NEVER = 255
TOURNAMENT, SAFETY = 1, 8     # Kinds of event.
FINAL = 113                   # The last event of the PC game. Behind it nothing stays locked.
MODES = "circuit", "drag", "sprint", "drift", "trial", "knockout"
EVENTS = dict(circuit=0, knockout=2, drift=3, drag=4, sprint=5, trial=5)  # As in src/race.c.
# The game's price categories in the order of the nine parts.
CATEGORIES = 16, 21, 18, 22, 24, 23, 19, 20, 17
LOOKS = 0, 4, 14              # The same for the paints, tints and lights of looks.py. A paint is free once it is unlocked.
COATS = 9, 11, 5, 12, 13, 8, 6, 10, 3, 2  # And for the parts of the body, in the order of src/shape.h.
ZONES = 1                     # And for the places of stickers. Its second level is for the sides of a car, and the third for the hood.
WIDE, VINYLS = 15, 7          # Of these two, the game only has prizes. The fourth level of any category is one, too.
PRIZE = 4
KINDS = dict(body=(0, 1+len(COATS)), part=(16, len(CATEGORIES)), vinyls=(31, 1))  # The first bit of each in a save, and how many there are.
CODES = 8                     # What an event unlocks and its prizes, a byte each. Those of the prizes are 128 and their bit.
CHOICES = 32                  # Events with prizes. A save has a bit for each.
POINTS = 8, 6, 4, 2
OPEN = 12
# What a safety race pays on each difficulty, until the first open event reaches the given number.
RESCUE = (50, (225, 300, 375)), (78, (525, 700, 825)), (NEVER, (2250, 3000, 3750))

TITLE, LINE, LINES, TEXT = 48, 560, 5, 512  # Bytes, pixels, lines and bytes.
COLUMN = 384                  # Pixels for a title in the list of events.
FIRST = "THE FIRST RACE", "This car is only on loan. Win the race, and its purse pays for one of your own."  # If the game says nothing.
EVENT = struct.Struct("<48s36s4B6B2B4B4B12B8B3I3I3II")
HEAD = struct.Struct("<4s2I27I9I24I30I27B24B9B30B2B")
LOAN = struct.Struct("<17I")
SECTOR = 2048


def advance(c):
    """The width of a character, as h_advance() in src/instruments.h has it."""
    return {" ": 5, ",": 5, "'": 5, "!": 6, ".": 6, "(": 6, ")": 6, "I": 8}.get(c, 10)


def clean(text):
    """Only characters that the guest can print. A percent sign stands for the time limit."""
    text = text.upper().replace("\u2019", "'").replace("&", "AND").replace("%S", "\0").replace("%", "").replace("\0", "%")
    allowed = instruments.LETTERS+"".join(instruments.SIGNS)+"'% "
    return " ".join("".join(c if c in allowed else " " for c in text).split())


def wrap(text):
    """Break a text into lines of at most LINE pixels."""
    lines, width = [""], 0
    for word in clean(text).split():
        # The limit reads like 1:35.
        size = sum(40 if c == "%" else advance(c) for c in word)
        if width and width+5+size > LINE:
            lines.append("")
            width = 0
        lines[-1] += " "*bool(width)+word
        width += 5*bool(width)+size
    return lines


def headline(title):
    """A title that fits the list of events."""
    if sum(map(advance, title)) <= COLUMN:
        return title
    words = title.split()
    while sum(map(advance, " ".join(words)+"...")) > COLUMN:
        words.pop()
    return " ".join(words)+"..."


def prizes(event):
    """Unique parts that no shop has. The player keeps one of them. The careers of older packages have none."""
    return event.get("prizes", [])


def bit(prize):
    kind, number = prize
    return KINDS[kind][0]+number


def _event(raw, at, language, cars):
    number, kind, mode = struct.unpack_from("<3I", raw, at)
    counts = opponents, stages, needs, rewards = [struct.unpack_from(form, raw, at+offset)[0] for form, offset in
                                                  (("<I", 0x128), ("<I", 0x98), ("<H", 0xaa), ("<I", 0x74))]
    require(number < SLOTS and mode < len(MODES) and 0 < stages <= STAGES and
            all(count <= most for count, most in zip(counts, (RIVALS, STAGES, NEEDS, REWARDS))),
            f"unsupported career event {number}")
    event = dict(id=number, kind=kind, mode=MODES[mode], stars=struct.unpack_from("<I", raw, at+0x18)[0],
                 title=clean(instruments.string(language, f"EVENT_{number}_TITLE", 256) or ""),
                 text=(instruments.string(language, f"EVENT_{number}_DESCRIPTION", 1024) or "").replace("^", " "),
                 stages=[], rivals=[], rewards=[], prizes=[], any=struct.unpack_from("<H", raw, at+0xa8)[0] == 1,
                 needs=list(struct.unpack_from(f"<{needs}h", raw, at+0x9c)),
                 traffic=struct.unpack_from("<I", raw, at+0x134)[0], band=struct.unpack_from("<f", raw, at+0x12c)[0])
    for name, offset in (("limit", 0x1c), ("purse", 0x28), ("factor", 0x13c)):
        event[name] = list(struct.unpack_from("<3f", raw, at+offset))
    for i in range(stages):
        track, laps, reverse = struct.unpack_from("<hBB", raw, at+0x78+4*i)
        event["stages"].append([track+convert.BACKWARD*bool(reverse), laps])
    for i in range(0 if MODES[mode] == "trial" else opponents):
        name, car, *skill = struct.unpack_from("<8s4xI3h", raw, at+0xd4+0x1c*i)
        event["rivals"].append(dict(name=clean(name.split(b"\0")[0].decode("latin-1")), car=car,
                                    skill=[s if 0 <= s <= 9 else 0 for s in skill]))
    for i in range(rewards):
        what, value, level = struct.unpack_from("<3I", raw, at+0x38+12*i)
        if what == 0 and value in CATEGORIES and 1 <= level <= 3:
            event["rewards"].append(["part", CATEGORIES.index(value), level])
        elif what == 0 and value in LOOKS and 1 <= level <= 3:
            event["rewards"].append(["look", LOOKS.index(value), level])
        elif what == 0 and value in COATS and 1 <= level <= 3:
            event["rewards"].append(["coat", COATS.index(value), level])
        elif what == 0 and value == ZONES and 2 <= level <= 3:
            event["rewards"].append(["zone", 0, level-1])
        elif what == 0 and value in CATEGORIES and level == PRIZE:
            part = CATEGORIES.index(value)
            if Levels._fields[part] in UNIQUE:  # One of them changes nothing about any car.
                event["prizes"].append(["part", part])
        elif what == 0 and value in (WIDE, *COATS) and level == PRIZE:
            event["prizes"].append(["body", (WIDE, *COATS).index(value)])
        elif what == 0 and value == VINYLS and level == PRIZE:
            event["prizes"].append(["vinyls", 0])
        elif what == 2:
            require(value in cars, f"event {number} unlocks an unknown car")
            event["rewards"].append(["car", cars[value]])
    return event


def read(data, cars):
    """The career of the PC game in the given folder, for the cars of a garage."""
    data = Path(data).resolve(strict=True)
    files = {name: convert.unpack((data/name).resolve(strict=True).read_bytes()) for name in
             ("FrontEnd/FrontB.lzc", "Global/GLOBALB.BUN")}
    front, language = files["FrontEnd/FrontB.lzc"], instruments._language(data)
    keys = {convert.solid_key(car.encode("ascii")): car for car in cars}
    events, prices, lent = [], {}, None
    for tag, start, end in convert.chunks(front, recursive=True):
        if tag == 0x34a02:
            require((end-start) % RECORD == 0, "bad career events")
            for at in range(start, end, RECORD):
                events.append(_event(front, at, language, keys))
                if events[-1]["id"] == 0:
                    events[-1].update(title=events[-1]["title"] or FIRST[0], text=events[-1]["text"] or FIRST[1])
                    lent = presets.presets(front).get(*struct.unpack_from("<I", front, at+LENT))
        elif tag == 0x34a01:
            for category, *levels in struct.iter_unpack("<4i16x", front[start:end-(end-start) % 32]):
                prices[category] = levels
    require(events and {*CATEGORIES, *LOOKS, *COATS} <= set(prices), "no career in this game data")
    require(lent is not None and lent.car in cars, "nobody knows the car for the first event")
    worth = {car: struct.unpack_from("<i", powertrain.find_record(files["Global/GLOBALB.BUN"], car), 0xc7c)[0]
             for car in cars}
    career = dict(events=sorted(events, key=lambda event: event["id"]), final=FINAL, cars=worth,
                  prices=[prices[category] for category in CATEGORIES],
                  looks=[[0, 0, 0], *(prices[category] for category in LOOKS[1:])],
                  coats=[prices[category] for category in COATS],
                  loan=dict(car=lent.car, parts=sorted(map(list, lent.parts.items()))))
    check(career)
    return career


def check(career):
    """Refuse a table that the guest cannot hold or play."""
    require(all(len(rows) == count and all(len(row) == 3 and min(row) >= 0 for row in rows) for rows, count in
                ((career["prices"], len(CATEGORIES)), (career["looks"], len(LOOKS)), (_coats(career), len(COATS)))),
            "prices of the career")
    require("loan" not in career or career["loan"]["car"] in career["cars"], "nobody can drive the car for the first event")
    known = {event["id"]: event for event in career["events"]}
    require(len(known) == len(career["events"]) and {0, career["final"]} <= set(known) and career["final"],
            "career events need different numbers")
    free = [career["cars"][car] for car, event in unlocks(career)[1].items() if event in (0, NEVER)]
    require(known[0]["kind"] == 0 and min(known[0]["purse"]) >= min(free, default=1e6), "nobody can pay for a first car")
    for number, event in known.items():
        where = f"career event {number}"
        require(0 <= number < SLOTS and event["mode"] in EVENTS, f"{where} is of an unknown kind")
        require(1 <= len(event["stages"]) <= (STAGES if event["kind"] == TOURNAMENT else 1) and
                all(1 <= laps <= 9 for _, laps in event["stages"]), f"{where}: stages")
        require(len(event["rivals"]) <= RIVALS and bool(event["rivals"]) != (event["mode"] == "trial"), f"{where}: rivals")
        require(event["mode"] not in ("knockout", "drift") or len(event["rivals"]) == RIVALS, f"{where} needs three rivals")
        require(event["mode"] != "knockout" or all(laps == RIVALS for _, laps in event["stages"]),
                f"{where}: a car leaves the race on each lap")
        require(len(event["needs"]) <= NEEDS and set(event["needs"]) <= set(known), f"{where} waits for an unknown event")
        require(all(0 < len(rival["name"]) < 12 for rival in event["rivals"]), f"{where}: names")
        require(0 <= event["traffic"] <= 3 and all(0 <= purse < 1e6 for purse in event["purse"]), f"{where}: purse")
        require(0 <= event.get("stars", 0) <= 5, f"{where} asks for too many stars")
        require(event["mode"] != "trial" or all(10 < limit < 1800 for limit in event["limit"]), f"{where}: time limit")
        require(len(event["rewards"])+len(prizes(event)) <= CODES and all(0 <= n < KINDS[kind][1] for kind, n in prizes(event)),
                f"{where}: prizes")
        require(len(event["title"]) < TITLE and len(wrap(event["text"])) <= LINES, f"{where} has a long text")
    require(not prizes(known[0]) and sum(bool(prizes(event)) for event in known.values()) <= CHOICES, "too many events with prizes")


def _coats(career):
    """Before version 0.19.0 the career had no parts of the body, and neither had the cars of the same package."""
    return career.get("coats") or [[0]*3]*len(COATS)


def unlocks(career):
    """The first event that names each level of a part or a look, each car, and the places for stickers on the sides and
    on the hood. The others are free from the start."""
    first = {}
    for event in career["events"]:
        for reward in event["rewards"]:
            first.setdefault(tuple(reward), event["id"])
    parts, looks, coats = ([first.get((kind, i, level), NEVER) for i in range(count) for level in (1, 2, 3)]
                           for kind, count in (("part", len(CATEGORIES)), ("look", len(LOOKS)), ("coat", len(COATS))))
    zones = [first.get(("zone", 0, level), NEVER) for level in (1, 2)]
    return parts, {car: first.get(("car", car), NEVER) for car in career["cars"]}, looks, coats, zones


def pack(career, courses, cars, rides=(), lent=None):
    """The table of src/career.h and the briefings, TEXT bytes for each of its places.

    courses and cars are the names on the disc, in its order. None if it lacks some of what the career needs.
    rides has the keys of the cars that the rivals can drive. One whose car is not among them drives any.
    lent is what loan.py says about the car for the first event. Without it that is the first car as it was built.
    """
    check(career)
    if not {str(track) for event in career["events"] for track, _ in event["stages"]} <= set(courses) or \
            set(career["cars"]) != set(cars):
        return None
    by_part, by_car, by_look, by_coat, by_zone = unlocks(career)
    head = HEAD.pack(b"NHC1", len(career["events"]), career["final"], *(p for row in career["prices"]+career["looks"] for p in row),
                     *(career["cars"].get(car, 0) for car in cars), *[0]*(24-len(cars)), *(p for row in _coats(career) for p in row),
                     *by_part, *(by_car[car] for car in cars), *[NEVER]*(24-len(cars)), *by_look, *by_coat, *by_zone)
    slots, briefings = [EVENT.pack(b"", b"", NEVER, *[0]*(EVENT_FIELDS-3))]*SLOTS, bytearray(SLOTS*TEXT)
    for event in career["events"]:
        names = b"".join(rival["name"].encode("ascii").ljust(12, b"\0") for rival in event["rivals"])
        rewards = [64+cars.index(row[1]) if row[0] == "car" else dict(part=0, look=32, coat=96, zone=126)[row[0]]+3*row[1]+row[2]-1
                   for row in event["rewards"]]+[128+bit(prize) for prize in prizes(event)]
        stages = event["stages"]
        slots[event["id"]] = EVENT.pack(
            headline(event["title"]).encode("ascii"), names, event["kind"], EVENTS[event["mode"]], len(stages), len(event["rivals"]),
            *event["needs"], *[NEVER]*(NEEDS-len(event["needs"])), event["any"], event["traffic"],
            *(courses.index(str(track)) for track, _ in stages), *[0]*(STAGES-len(stages)),
            *(1 if event["mode"] in ("drag", "sprint", "trial") else laps for _, laps in stages), *[0]*(STAGES-len(stages)),
            *(event["rivals"][i]["skill"][level] if i < len(event["rivals"]) else 0 for level in range(3) for i in range(RIVALS)),
            *(rides.index(rival["car"]) if rival.get("car") in rides else NEVER for rival in event["rivals"]),
            *[NEVER]*(RIVALS-len(event["rivals"])),
            *rewards, *[NEVER]*(CODES-len(rewards)), *map(round, event["purse"]),
            *(round(60*limit) if event["mode"] == "trial" else 0 for limit in event["limit"]),
            *(round(256*factor) for factor in event["factor"]), round(256*event["band"]))
        text = "\n".join(wrap(event["text"])).encode("ascii")
        briefings[TEXT*event["id"]:TEXT*event["id"]+len(text)] = text
        require(len(text) < TEXT, "a briefing is too long")
    lent = lent or dict(car=cars[0], look=0, coat=[0]*3, layers=[0]*4, stickers=[0]*7, accent=0)
    loan = LOAN.pack(1+cars.index(lent["car"]), lent["look"], *lent["coat"], *lent["layers"], *lent["stickers"], lent["accent"])
    return head+b"".join(slots)+loan, bytes(briefings)


EVENT_FIELDS = 2+4+6+2+4+4+12+8+3+3+3+1


class Career:
    """The rules, in the words of the player's save page. asked has the stars for the looks of the car that an event
    wants, by its number. worth and steps say what the looks bring and what each star takes, see scripts/style.py."""
    def __init__(self, career, asked=(), worth=(), steps=()):
        self.events = {event["id"]: event for event in career["events"]}
        self.final = career["final"]
        self.prices, self.look_prices, self.worth = career["prices"], career["looks"], career["cars"]
        self.coat_prices = _coats(career)
        self.by_part, self.by_car, self.by_look, self.by_coat, self.by_zone = unlocks(career)
        self.cash = self.earned = 0
        self.car, self.bought, self.fitted, self.looks = None, set(), [0]*len(CATEGORIES), set()
        self.coat, self.coats = [(0, 0)]*len(COATS), set()  # The number and level of each part of the body, and all that are paid for.
        self.body = 0                     # The number of the wide body.
        self.color = [(0, 0)]*len(LOOKS)  # The same for its paint, its tint and its light. They are paid for in self.looks.
        self.asked, self.look_worth, self.steps = dict(asked), worth, steps
        self.won, self.used = set(), set()
        self.taken, self.gained = set(), set()  # The events whose prize the player has, and the bits of these prizes.

    def begin(self, level):
        """Win the first event, in the car on loan."""
        self.finish(0, level, True)

    def offered(self):
        """The cars that the player's cash pays for without another one to trade in."""
        return [car for car in self.showroom() if self.worth[car] <= self.cash]

    def choose(self, car):
        """The first car of the player's own."""
        require(car in self.offered(), "the first car is too expensive")
        self.cash -= self.worth[car]
        self.car = car

    def free(self, event):
        """Whether something that this event unlocks can be bought."""
        return event == NEVER or event in self.won or self.final in self.won

    def showroom(self):
        return [car for car, event in self.by_car.items() if self.free(event)]

    def missing(self):
        """Unlocked part levels that the player has not bought."""
        return [(part, level) for part in range(len(CATEGORIES)) for level in (1, 2, 3)
                if self.free(self.by_part[3*part+level-1]) and (part, level) not in self.bought]

    def stars(self):
        """The whole stars of the car, and the price of the cheapest look that brings it closer to the next one."""
        levels, best = [level for _, level in self.coat+self.color], None
        if self.body:
            levels[:3] = [PRIZE]*3  # It has the bumpers and the skirts in it.
        points = [row[level-1] if level else 0 for row, level in zip(self.look_worth, levels)]
        for i, row in enumerate(self.look_worth):
            kind = i-len(COATS)
            prices, by = (self.coat_prices[i], self.by_coat[3*i:3*i+3]) if kind < 0 else (self.look_prices[kind], self.by_look[3*kind:3*kind+3])
            for level in (1, 2, 3):  # Nobody sells the fourth one.
                if row[level-1] > points[i] and (self.free(by[level-1]) or (kind == 0 and (level == 1 or (level == 2 and self.free(by[2]))))):
                    best = prices[level-1] if best is None else min(best, prices[level-1])
        return sum(sum(points) >= step for step in self.steps), best or 0

    def ready(self, event):
        if event["id"] == 0 or event["kind"] == SAFETY or event["id"] in self.won:
            return False
        done = [need in self.won for need in event["needs"]]
        return any(done) if event["any"] else all(done)

    def opened(self):
        """The events on the map. A player who can neither race nor pay for the parts or looks gets a safety race."""
        found = [number for number, event in self.events.items() if self.ready(event)]
        if self.stuck(found):
            safety = [number for number, event in self.events.items() if event["kind"] == SAFETY]
            if safety and set(safety) <= self.used:
                self.used.clear()
            found += [number for number in safety if number not in self.used][:1]
        return sorted(found)[:OPEN]

    def stuck(self, found):
        if not found or any(self.events[number]["kind"] != TOURNAMENT for number in found):
            return False
        has, price = self.stars()
        return (sum(self.prices[part][level-1] for part, level in self.missing()) > self.cash or
                (all(self.asked.get(number, 0) > has for number in found) and price > self.cash))

    def lock(self, number):
        """Why an open event cannot start: the car needs stars, a safety race comes first, or a tournament needs all parts."""
        event = self.events[number]
        if event["kind"] == SAFETY:
            return None
        if self.asked.get(number, 0) > self.stars()[0]:
            return "stars"
        if any(self.events[other]["kind"] == SAFETY for other in self.opened()):
            return "safety"
        return "parts" if event["kind"] == TOURNAMENT and self.missing() else None

    def race(self, number, orders, broken=()):
        """Whether the player, racer 3, wins an event, and the points. orders has the racers of every stage by place."""
        event, points = self.events[number], [0]*4
        for stage, order in enumerate(orders[:len(event["stages"])]):
            for place, racer in enumerate(order):
                points[racer] += POINTS[place]
            if stage in broken:
                return False, stage, points[3]
        if event["kind"] == TOURNAMENT:
            return max(points[:len(event["rivals"])], default=0) <= points[3], stage, points[3]
        return orders[0][0] == 3, 0, points[3]

    def purse(self, number, level):
        if self.events[number]["kind"] != SAFETY:
            return round(self.events[number]["purse"][level])
        first = min([other for other in self.opened() if self.events[other]["kind"] != SAFETY], default=0)
        return next(purse for most, purse in RESCUE if first < most)[level]

    def buy(self, part, level):
        """Fit a level of a part, and pay for it the first time."""
        if level and (part, level) not in self.bought:
            if not self.free(self.by_part[3*part+level-1]):
                return "locked"
            if self.prices[part][level-1] > self.cash:
                return "money"
            self.cash -= self.prices[part][level-1]
            self.bought.add((part, level))
        self.fitted[part] = level
        return None

    def look(self, kind, number, level):
        """Pay for a paint, a tint or a light, the first time. The third level of paint brings the second one along."""
        free = [self.free(self.by_look[3*kind+i-1]) for i in range(1, 4)]
        if level and not (free[level-1] or (kind == 0 and (level == 1 or (level == 2 and free[2])))):
            return "locked"
        cost = self.look_prices[kind][level-1] if level and (kind, number) not in self.looks else 0
        if cost > self.cash:
            return "money"
        self.cash -= cost
        self.looks.add((kind, number))
        self.color[kind] = number, level
        return None

    def dress(self, kind, number, level):
        """Fit a part of the body, and pay for it the first time. Nobody sells the unique ones."""
        owned = (kind, number) in self.coats
        if level and not (owned if level == PRIZE else self.free(self.by_coat[3*kind+level-1])):
            return "locked"
        cost = self.coat_prices[kind][level-1] if level and not owned else 0
        if cost > self.cash:
            return "money"
        self.cash -= cost
        self.coats.add((kind, number))
        self.coat[kind] = number, level
        return None

    def groom(self, offers, stars):
        """Buy the best looks on offer, one kind after the other, until the car has so many stars. offers has the level
        of each number of each kind, first the parts of the body, then paint, tint and light. Their first number is none."""
        for i, levels in enumerate(offers):
            for number in sorted(range(len(levels)), key=lambda number: -levels[number]):
                if self.stars()[0] >= stars:
                    return
                kind = i-len(COATS)
                if not (self.look(kind, number, levels[number]) if kind >= 0 else self.dress(i, number, levels[number])):
                    break

    def trade(self, car):
        """Another car for the difference in price. The parts move over."""
        cost = max(0, self.worth[car]-self.worth[self.car])
        if car not in self.showroom():
            return "locked"
        if cost > self.cash:
            return "money"
        self.cash -= cost
        self.car = car
        return None

    def owes(self):
        """The first event that the player has won and whose prize nobody has taken yet."""
        return next((number for number in sorted(self.won-self.taken) if prizes(self.events[number])), None)

    def take(self, prize=None, number=0):
        """Keep a prize of the event that owes one, and put it on the car at once. number is the place of a part of the body among
        those of its kind. Without a prize the car has no such part, and the next one gets its own."""
        event = self.owes()
        require(event is not None, "nobody owes a prize")
        offered = prizes(self.events[event])
        require(prize is None or list(prize) in offered, "another event has this prize")
        self.taken.add(event)
        self.gained.update(map(bit, offered if prize is None else [prize]))
        if prize and prize[0] == "body":
            kind = prize[1]
            self.coats.add((kind-1, number))
            if kind < 4:
                self.body = 0 if kind else number  # Whoever puts on a bumper or skirts takes the wide body off.
            if kind:
                self.coat[kind-1] = number, PRIZE

    def finish(self, number, level, won):
        """A win pays and unlocks. A lost event can be raced again."""
        paid = self.purse(number, level) if won else 0
        if self.events[number]["kind"] == SAFETY:
            self.used.add(number)
        elif won:
            self.won.add(number)
        self.cash += paid
        self.earned += paid
        return paid


def write(package, data, cars):
    """Put the career of the PC game into a private v19 package. scripts/hub.py takes it from there."""
    career = read(data, cars)
    (Path(package)/FILE).write_text(json.dumps(career, indent=1)+"\n", encoding="utf-8")
    return dict(events=len(career["events"]), cars=len(career["cars"]))
