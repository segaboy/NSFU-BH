# SPDX-License-Identifier: Apache-2.0
"""Made-up rankings, magazines, records and credits for the made-up game. No racer, magazine or person in here exists."""
from random import Random

if __package__:
    from . import papers
else:
    import papers

RACERS = """ANVIL BIRCH COMET DELTA EMBER FLINT GROVE HAZEL INDIGO JASPER KITE LARCH MAPLE NIMBUS ONYX PEPPER QUARTZ RAVEN SABLE TOPAZ UMBER
VELVET WILLOW XENON YARROW ZEPHYR ACORN BASALT CEDAR DUNE ECHO FABLE GINGER HARBOR IVORY JUNIPER KESTREL LANTERN MARBLE NUTMEG OTTER PEBBLE
QUILL ROCKET SAFFRON THISTLE UTOPIA VIOLET WALNUT YONDER ZINNIA AMBER BISCUIT CLOVER DRIZZLE ERMINE FERN GALAXY HICKORY ISLAND JIGSAW KOALA
LOTUS MANGO""".split()
# What a win of an event in demo.career() brings: a page and a place there, or a magazine.
RANKS = {1: (0, 8), 2: (3, 9), 3: (1, 6), 5: (0, 5), 6: (2, 7), 9: (0, 1)}
ISSUES = {2: 0, 6: 1, 7: 2, 9: 3}
# Ticks to beat, or points in a lap. The test driver of line.py beats those of the strip and of South Loop.
RECORDS = {"1001": 1300, "1002": 1500, "1003": 700, "1102": 1900, "1201": 2100, "1302": 4000, "2001": 1250}
MAGAZINES = (
    ("DOWNSTREAM", "The river has a new captain, and it does not float."),
    ("SIDEWAYS TODAY", "Nobody has seen the front of this car. It always comes around the bend with its door first."),
    ("THREE STREETS", "One cup, three streets and a car that wins all of them. We asked its driver how, and got a ride instead of an answer."),
    ("NIGHT SHIFT", "While the city sleeps, somebody else is at work."),
    ("KERB AND GUTTER", "A quiet month."), ("SPARE WHEEL", "All about the fifth one."), ("LOW BEAM", "What one sees at night."),
    ("THE LONG WAY HOME", "Forty roads that lead nowhere."), ("PIT WALL", "People who wait for other people."), ("DOUBLE CLUTCH", "Gears, and how to miss them."),
    ("GRIDLIGHT ILLUSTRATED", "Pictures of a town that nobody finds."),
    ("BOLT ON", "Nine parts from the first shelf, and all of them fit."), ("TORQUE TALK", "Nine better parts. The neighbours have moved out."),
    ("FULL HOUSE", "There is nothing left to buy for this engine."),
    ("FIRST STAR", "People turn around for this car now."),
    ("FRESH PAINT", "New from bumper to bumper."), ("CHROME CORNER", "One has to look twice, and most people do."),
    ("SHOW AND SHINE", "Every part of this car has been on our wish list."), ("ONE OF ONE", "Nobody else has one of these, and nobody else ever will."),
    ("QUARTER MILE POST", "The strip has a new record."), ("LAP CHART", "Faster around the block than anybody before."),
    ("ANGLE", "More points in one lap than the yard has ever seen."), ("FROM HERE TO THERE", "Nobody has made this trip in less time."))
CREDITS = """=THE MADE-UP GAME

-STREETS LAID BY
PIP COBBLE
MARLO KERB

-LAMPS LIT BY
EVE SODIUM
OSKAR HALOGEN
IDA FILAMENT

-CARS FOLDED BY
TOVE PAPER
JON SCISSORS

-ENGINES HUMMED BY
FOUR CYLINDERS
SIX CYLINDERS

-NOODLES
THE BAR AT SOUTH LOOP

-THANKS TO
EVERYBODY WHO STOPPED AT THE RED LIGHTS

NOBODY IN THIS LIST EXISTS"""


def read():
    """The papers of the made-up game, as papers.read() returns them."""
    random, lists = Random(7), []
    rows = [random.sample(range(papers.RACERS), papers.PLACES) for _ in range(papers.PAGES)]
    for _ in range(papers.story.SLOTS):
        for row in rows:                     # From event to event one of them overtakes, and sometimes there is a new face.
            at = random.randrange(papers.PLACES-1)
            row[at], row[at+1] = row[at+1], row[at]
            if random.random() < .3:
                row[-1] = random.choice([racer for racer in range(papers.RACERS) if racer not in row])
        lists.append([list(row) for row in rows])
    sizes = {"=": 3, "-": 2}
    lines = [[sizes.get(line[:1], papers.PLAIN if line else papers.SPACE), line.lstrip("=-")] for line in CREDITS.splitlines()]
    return dict(racers=list(RACERS), modes=list(papers.MODES), lists=lists, ranks={str(event): list(row) for event, row in RANKS.items()},
                issues={str(event): issue for event, issue in ISSUES.items()}, records=dict(RECORDS), credits=lines,
                magazines=[dict(title=title, text=papers.wrap(papers.plain(text), 560)) for title, text in MAGAZINES])
