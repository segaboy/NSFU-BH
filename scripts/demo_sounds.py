# SPDX-License-Identifier: Apache-2.0
"""Made-up sounds, so that the game can be heard without game data. All of them are calculated, none is a recording."""
import numpy as np

import soundbank
from soundbank import Clip

RATE = 22050
FAMILY = {"COUPE": 1, "HATCH": 0}
# The engines by their number: cylinders, how unlike each other they are, the speed of their slow loops, and the redline.
ENGINES = (4, .10, 2000, 7400), (6, .08, 1800, 7000), (4, .30, 2400, 8600), (8, .22, 1750, 6200)


def hill(f, *peaks):
    """How strongly a body answers each frequency. Each peak has its frequency, its width and its height."""
    return sum(height/(1+((f-at)/wide)**2) for at, wide, height in peaks)


def even(pcm, loud, most=30000):
    """The sound with this loudness. What is too high for the numbers is bent instead of cut."""
    pcm = pcm*loud/np.sqrt(np.mean(np.square(pcm)))
    return most*np.tanh(pcm/most)


def noise(random, seconds, shape):
    """Noise that repeats without a seam. shape says how loud each frequency is."""
    count = int(seconds*RATE)
    f = np.fft.rfftfreq(count, 1/RATE)
    return np.fft.irfft(shape(f)*np.exp(2j*np.pi*random.random(len(f))), count)


def motor(random, cylinders, unlike, speed, level, exhaust, power=1.):
    """A loop of an engine at one speed. Every ignition is a push on a body that rings, and no two are the same. Without power
    they are softer and less even, and less of the metal is heard."""
    count, fine = int(1.5*RATE), 8
    turns = round(speed/120*count/RATE)             # Each cylinder ignites once in two turns of the crankshaft.
    pushes = np.arange(turns*cylinders)
    late, strong = unlike*random.normal(0, .12, cylinders), 1+unlike*random.normal(0, 1.4, cylinders)
    at = (pushes+late[pushes % cylinders]+random.normal(0, .012, len(pushes)))*count*fine/len(pushes)
    size = strong[pushes % cylinders]*(1+random.normal(0, .09+.2*(1-power), len(pushes)))
    train = np.zeros(count*fine)
    np.add.at(train, np.floor(at).astype(int) % len(train), size)
    f = np.fft.rfftfreq(count, 1/RATE)
    if exhaust:
        body = hill(f, (95, 60, 1.), (210+20*level, 110, .8), (520, 220, .28+.06*level), (1500, 700, .05+.03*level))
    else:
        body = hill(f, (180, 120, .7), (430, 160, .7), (980, 260, .45), (2300, 600, .22+.03*level), (4800, 1400, .06+.02*level))
    body = body/(1+(1-power)*(f/900)**2)
    pcm = np.fft.irfft(np.fft.rfft(train)[:len(f)]*body*np.exp(-1j*f/700)*(f > 25)/fine, count)
    # The faster it turns, the more air and metal is heard beside the ignitions.
    hiss = noise(random, count/RATE, lambda f: hill(f, (1400, 900, 1.), (5200, 2500, .5)))
    beat = 1+.6*np.cos(2*np.pi*len(pushes)*np.arange(count)/count)
    pcm = pcm/np.std(pcm)+hiss/np.std(hiss)*beat*(.10+.10*speed/8000)*(.6 if exhaust else 1.)
    return Clip(even(pcm, 5200+2400*power), RATE, (0, count), speed=120*turns*RATE/count)


def motors(random, family, level):
    """The loops of an engine and those of its exhaust: a slow and a fast one while the car coasts, and the same two on the throttle."""
    cylinders, unlike, slow, _ = ENGINES[family]
    return [[motor(random, cylinders, unlike, speed, level, exhaust, power) for power in (.2, 1.) for speed in (slow, 2*slow)] for exhaust in (False, True)]


def curves(family):
    """How they change with the speed of the engine."""
    return soundbank.usual(ENGINES[family][3], .05+.04*family)


def fall(seconds, half):
    """An end that takes this many seconds for each half of its height."""
    t = np.arange(int(seconds*RATE))/RATE
    return .5**(t/half)*np.minimum(1, (seconds-t)/(.1*seconds))


def gears(random, level):
    """The clutch closes with a knock. When it opens, the turbocharger lets off its air."""
    knock = noise(random, .16, lambda f: hill(f, (140, 60, 1.), (900, 300, .35), (2600, 900, .2)))*fall(.16, .018)
    seconds = .22+.07*level
    air = noise(random, seconds, lambda f: hill(f, (3400-300*level, 1300, 1.), (700, 300, .3)))*fall(seconds, .05+.02*level)
    return [Clip(even(knock, 5200), RATE), Clip(even(air, 3000+900*level), RATE)]


def knock(random, size, car):
    """A hit in one of three strengths: a deep thud, and the ringing of metal."""
    seconds = .35+.2*size
    thud = noise(random, seconds, lambda f: hill(f, (70+30*(2-size), 45, 1.), (420, 260, .35)))*fall(seconds, .05+.02*size)
    crack = noise(random, seconds, lambda f: hill(f, (2200, 1500, 1.), (5200, 2400, .5)))*fall(seconds, .02+.012*size)
    t = np.arange(len(thud))/RATE
    ring = sum(np.sin(2*np.pi*f*t+random.random()*6.28)*.5**(t/(.03+.05*random.random())) for f in random.uniform(500, 3800, 9 if car else 4))
    pcm = thud/np.std(thud)+crack/np.std(crack)*(.4+.25*size)+ring/np.std(ring)*(.5 if car else .25)
    return Clip(even(pcm*np.minimum(1, (seconds-t)/.05), 6400), RATE)


def tone(notes, seconds=.09, half=.05):
    """A few short notes after each other, as (frequency, share of an octave higher)."""
    parts = []
    for i, (f, high) in enumerate(notes):
        length = seconds if i < len(notes)-1 else 2.5*seconds
        t = np.arange(int(length*RATE))/RATE
        parts.append((np.sin(2*np.pi*f*t)+high*np.sin(4*np.pi*f*t)+.3*high*np.sin(6*np.pi*f*t))*fall(length, half)*np.minimum(1, t/.002))
    return Clip(even(np.concatenate(parts), 5200), RATE)


def common(random):
    """The tones of the menu, the wind, and what happens when the car touches something."""
    tones = [tone([(660, .3), (880, .3)], .03), tone([(880, .3), (660, .3)], .03), tone([(740, .3)]), tone([(830, .3)]),
             tone([(880, .4), (1318, .4)], .06, .09), tone([(740, .4), (494, .4)], .06, .07), tone([(988, .5), (784, .5), (988, .5)], .11, .08)]
    wind = noise(random, 2.5, lambda f: hill(f, (160, 160, 1.), (600, 420, .4), (1900, 1100, .1)))
    t = np.arange(len(wind))/len(wind)
    wind *= 1+.18*np.sin(2*np.pi*3*t)+.12*np.sin(2*np.pi*7*t+1)
    scrape = noise(random, 1.4, lambda f: hill(f, (2700, 220, 1.), (3900, 300, .8), (1300, 180, .5), (6500, 1800, .3), (300, 160, .35)))
    rough = noise(random, 1.4, lambda f: hill(f, (28, 14, 1.)))
    scrape *= np.maximum(.2, 1+.5*rough/np.std(rough))
    loops = [Clip(even(pcm, loud), RATE, (0, len(pcm))) for pcm, loud in ((wind, 6500), (scrape, 6000))]
    return soundbank.common(tones, *loops, [knock(random, size, car) for car in (False, True) for size in range(3)])


def tyres(random, drift, better):
    """The tyres when the car slides, and when its wheels spin."""
    high = 1.12 if better else 1.
    side = noise(random, 1.5, lambda f: hill(f, (980*high, 14, 1.), (1340*high, 22, .55), (1960*high, 30, .45), (2900*high, 70, .22),
                                             (900, 500, .035 if drift else .02), (180, 100, .05)))
    spin = noise(random, 1.5, lambda f: hill(f, (620*high, 24, 1.), (870*high, 40, .6), (1500*high, 120, .3), (2600, 1200, .08), (140, 90, .16)))
    return soundbank.tyres(*(Clip(even(pcm, 7000), RATE, (0, len(pcm))) for pcm in (side, spin)))


def nitrous(random, better):
    """The gas while it burns, its end and its start."""
    burn = noise(random, 1.5, lambda f: hill(f, (2400, 700, .8), (900, 300, .5), (110, 60, 1.6+.8*better))/(1+(f/3500)**4))
    out = noise(random, .4, lambda f: hill(f, (1900, 900, 1.), (300, 200, .5))/(1+(f/4000)**4))*fall(.4, .06)
    on = noise(random, .5, lambda f: hill(f, (2600, 1100, .8), (90, 50, 1.8))/(1+(f/4500)**4))*fall(.5, .12)
    return soundbank.nitrous(Clip(even(burn, 4800), RATE, (0, len(burn))), Clip(even(out, 4200), RATE), Clip(even(on, 6000), RATE))


def banks():
    """All groups of soundbank.BANKS."""
    random = np.random.default_rng(20)
    found = {"common": common(random)}
    for family in range(len(ENGINES)):
        for level in range(soundbank.LEVELS):
            found[f"engine {family} {level}"] = soundbank.engine(*motors(random, family, level), gears(random, level), curves(family))
    found["rivals"] = soundbank.rivals(found)
    for name in ("tyres", "tyres 2", "drift tyres", "drift tyres 2"):
        found[name] = tyres(random, name.startswith("drift"), name.endswith("2"))
    for name in ("nitrous", "nitrous 2"):
        found[name] = nitrous(random, name.endswith("2"))
    return found
