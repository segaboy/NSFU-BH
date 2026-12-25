# SPDX-License-Identifier: Apache-2.0
"""Made-up movies, so that the game can show some without game data. A street between two rows of houses, the back of a
car and a few words are worked out for each picture. The sound comes from the instruments of demo_songs.py."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import demo_songs as band
from moviebank import HIGH, RATE, WIDE, Movie, split
from songbank import RATE as SAMPLES

FAR, HORIZON = 250., 100          # How long the lens is, and the row of the horizon.
EYE, ROAD = 1.5, 11.              # Meters: how high the camera is, and from the middle of the street to the houses.
LONG, TALL = 1024, 128            # The picture of the houses, half a meter for each of its points.


class Street:
    """A street at night. Its houses repeat after half a kilometer."""
    def __init__(self, seed, sky, light):
        random = np.random.default_rng(seed)
        self.sky, self.light = np.array(sky, np.float32), np.array(light, np.float32)
        self.walls = np.zeros((2, LONG, TALL, 3), np.float32)
        self.roofs = np.zeros((2, LONG), np.float32)
        for side in range(2):
            at = 0
            while at < LONG:
                size, floors = int(random.integers(20, 60)), int(random.integers(3, 17))
                house, paint = self.walls[side, at:at+size], random.uniform(.05, .13)*(.6+.4*self.light)
                house[:, :7*floors+6] = paint
                for x in range(2, len(house)-4, 5):         # Windows of a meter and a half, three and a half apart.
                    for y in range(9, 7*floors+3, 7):
                        house[x:x+3, y:y+4] = random.choice([.04, .5, .95], p=[.62, .23, .15])*np.array([1, .84, .55])
                shop = band_of(random)                      # The shop below has a lit window and a sign.
                house[2:-2, 1:5] = .75*shop
                house[3:-3, 6:8] = shop if random.random() < .7 else 0
                self.roofs[side, at:at+size] = (7*floors+6)/2
                at += size
        across, down = np.meshgrid((np.arange(WIDE)-WIDE/2+.5)/FAR, (HORIZON-np.arange(HIGH)-.5)/FAR)
        self.across, self.down = across.astype(np.float32), down.astype(np.float32)
        stars = random.random((HIGH, WIDE)) > .9985
        self.stars = (stars*random.uniform(.2, 1, stars.shape))[:, :, None].astype(np.float32)

    def picture(self, place, side=0., turn=0.):
        """What the camera sees from here: how far along the street, how far from its middle, and where it looks."""
        x, z = self.across+turn, 1-self.across*turn
        away = np.where(np.abs(x) < 1e-3, 1e4, (np.where(x > 0, ROAD, -ROAD)-side)/np.where(np.abs(x) < 1e-3, 1, x))
        ground = np.where(self.down < 0, -EYE/np.minimum(self.down, -1e-4), 1e5)
        road = ground < away
        wall = (x > 0).astype(np.int8)
        # The wet road shows the houses upside down. The third line is the way to the wall behind the mirror.
        height = np.abs(EYE+away*self.down)
        along = np.minimum(away*z, 4000)
        column = ((place+along)*2).astype(np.int32) % LONG
        seen = height < self.roofs[wall, column]
        rgb = self.walls[wall, column, np.minimum(height*2, TALL-1).astype(np.int32)]*seen[:, :, None]
        haze = np.exp(-along/90)[:, :, None]
        sky = self.sky*np.exp(-6*np.abs(self.down))[:, :, None]+self.stars*(self.down > .05)[:, :, None]
        rgb = np.where(seen[:, :, None], rgb*haze+.6*self.sky*(1-haze), sky)
        # The road has three lines, and shines more where it is far away.
        over, far = side+ground*x, place+ground*z
        line = (np.abs(over) < .09) & (far % 9 < 5) | (np.abs(np.abs(over)-7.5) < .08)
        near = np.exp(-np.minimum(ground*z, 4000)/60)
        asphalt = .035+.5*line*near+.03*self.light.mean()*near
        return np.where(road[:, :, None], asphalt[:, :, None]+(.5-.25*near)[:, :, None]*rgb, rgb)


def band_of(random):
    """The color of a sign."""
    return np.array([(1, .25, .3), (.2, .8, 1), (1, .7, .2), (.35, 1, .5), (.9, .35, 1)][int(random.integers(5))], np.float32)


def tail(paint, brakes=False):
    """The back of a car, 320 points wide, with how much of it covers what is behind."""
    picture = Image.new("RGBA", (320, 190), (0, 0, 0, 0))
    pen = ImageDraw.Draw(picture)
    dark, edge = tuple(int(.45*c) for c in paint), tuple(min(255, int(1.3*c)) for c in paint)
    pen.ellipse((30, 128, 88, 186), fill=(8, 8, 10, 255))
    pen.ellipse((232, 128, 290, 186), fill=(8, 8, 10, 255))
    pen.polygon([(78, 12), (242, 12), (276, 66), (44, 66)], fill=(*dark, 255))       # The roof and the window,
    pen.polygon([(88, 20), (232, 20), (258, 62), (62, 62)], fill=(24, 34, 46, 255))
    pen.polygon([(98, 22), (140, 22), (112, 60), (68, 60)], fill=(58, 76, 96, 255))
    pen.rounded_rectangle((18, 60, 302, 150), 20, fill=(*paint, 255))                # the body,
    pen.rectangle((26, 74, 294, 77), fill=(*edge, 255))
    pen.rounded_rectangle((26, 124, 294, 168), 12, fill=(*dark, 255))                # the bumper,
    pen.rectangle((16, 34, 304, 43), fill=(*edge, 255))                              # the wing on two feet,
    pen.rectangle((60, 43, 68, 64), fill=(*dark, 255))
    pen.rectangle((252, 43, 260, 64), fill=(*dark, 255))
    pen.rectangle((126, 104, 194, 124), fill=(214, 214, 190, 255))                   # the plate and two pipes.
    pen.text((134, 106), "NOBODY", fill=(30, 30, 40, 255), font=ImageFont.load_default(14))
    for x in (74, 222):
        pen.ellipse((x, 150, x+24, 172), fill=(130, 130, 140, 255))
        pen.ellipse((x+4, 153, x+20, 169), fill=(14, 14, 16, 255))
    for x in (30, 66, 226, 262):
        pen.ellipse((x, 84, x+28, 112), fill=(255, 70, 56, 255) if brakes else (190, 20, 24, 255))
        pen.ellipse((x+8, 92, x+20, 104), fill=(255, 226, 200, 255) if brakes else (255, 90, 76, 255))
    return np.asarray(picture, np.float32)/255


def put(rgb, sprite, x, y, width):
    """Draw a sprite of this width with the middle of its lower edge at a place, and its reflection below it."""
    size = max(2, round(width)), max(2, round(width*sprite.shape[0]/sprite.shape[1]))
    small = np.asarray(Image.fromarray((255*sprite).astype(np.uint8)).resize(size, Image.Resampling.BOX if width < sprite.shape[1] else
                                                                           Image.Resampling.BILINEAR), np.float32)/255
    for part, top, share in ((small, round(y)-size[1], 1.), (small[::-1], round(y), .3)):
        left = round(x-size[0]/2)
        y0, x0, y1, x1 = max(0, top), max(0, left), min(HIGH, top+size[1]), min(WIDE, left+size[0])
        if y0 < y1 and x0 < x1:
            here, place = part[y0-top:y1-top, x0-left:x1-left], rgb[y0:y1, x0:x1]
            place += share*here[:, :, 3:]*(here[:, :, :3]-place)


def glow(rgb, share=.8):
    """Bright places shine on the ones around them."""
    small = Image.fromarray((255*np.clip(rgb-.45, 0, 1)).astype(np.uint8)).resize((WIDE//4, HIGH//4), Image.Resampling.BOX)
    return rgb+share*np.asarray(small.filter(ImageFilter.GaussianBlur(3)).resize((WIDE, HIGH), Image.Resampling.BILINEAR), np.float32)/255


def words(text, size, y, spread=0):
    """How much each point belongs to these letters."""
    mask, font = Image.new("L", (WIDE, HIGH)), ImageFont.load_default(size)
    pen = ImageDraw.Draw(mask)
    lengths = [pen.textlength(letter, font)+spread for letter in text]
    x = (WIDE-sum(lengths)+spread)/2
    for letter, length in zip(text, lengths):
        pen.text((x, y), letter, 255, font, "lm")
        x += length
    return np.asarray(mask, np.float32)[:, :, None]/255


def step(t, start, stop):
    """From zero to one between two times, softly at both ends."""
    x = min(max((t-start)/(stop-start), 0), 1)
    return x*x*(3-2*x)


def shaded(rgb, t, seconds):
    """Fade in and out, and split the picture for the motion decoder."""
    return split(255*np.clip(rgb*min(step(t, 0, .35), 1-step(t, seconds-.4, seconds-.05)), 0, 1))


# ----------------------------------------------------------------- pictures

def logo(seconds):
    """Letters in the dark, and a light that goes over them."""
    big, small = words("NOBODY PICTURES", 26, 100, 4), words("NOTHING IN HERE IS REAL", 11, 132, 3)
    line = np.exp(-np.square((np.arange(HIGH)-117)/1.3))[:, None, None]
    ink = np.array([.55, .8, 1], np.float32)
    across = np.arange(WIDE)[None, :, None]
    for n in range(round(seconds*RATE)):
        t = n/RATE
        beam = np.exp(-np.square((across-(-80+260*t))/34))
        open_ = np.exp(-np.square((across-WIDE/2)/(4+150*step(t, .1, .9)))**2)
        rgb = big*(.25+.9*step(t, .4, 1.2)*.6*ink+1.2*beam)*step(t, .3, .9)+small*.7*step(t, 1., 1.6)+line*open_*ink*(.5+beam)
        yield shaded(glow(rgb), t, seconds)


def ride(seconds, street, cars, speed=34., title="", under="", sway=1.):
    """Behind some cars. Each has its picture, its side of the street, and how far ahead it is at the start and at the end."""
    if title:
        box = np.zeros((HIGH, WIDE), np.uint8)      # The letters lie on something dark.
        box[34:98, 20:300] = 255
        shade = np.asarray(Image.fromarray(box).filter(ImageFilter.GaussianBlur(14)), np.float32)[:, :, None]/255
        big, small = words(title, 34, 58, 2), words(under, 12, 84, 2)
    for n in range(round(seconds*RATE)):
        t = n/RATE
        side, turn = 1.6*sway*np.sin(.9*t), .05*sway*np.sin(.9*t+.8)
        rgb = street.picture(speed*t, side, turn)
        for sprite, over, first, last in sorted(cars, key=lambda car: -(car[2]+(car[3]-car[2])*t/seconds)):
            away = first+(last-first)*step(t, 0, seconds)
            x = WIDE/2+FAR*((over+.5*np.sin(1.3*t+over)-side)/away-turn)
            put(rgb, sprite, x, HORIZON+FAR*EYE/away, FAR*1.9/away)
        if title:
            show = step(t, .5, 1.1)*(1-step(t, seconds-1, seconds-.5))
            rgb = rgb*(1-.45*show*shade)+show*(big*np.array([1, .95, .8], np.float32)+.8*small)
        yield shaded(glow(rgb), t, seconds)


def dial(seconds):
    """The lesson for the drag strip: a needle, its green part, and when to shift."""
    y, x = np.mgrid[:HIGH, :WIDE].astype(np.float32)
    x, y = x-WIDE/2, y-150
    far, angle = np.hypot(x, y), np.degrees(np.arctan2(-x, -y))      # Zero is up, and more is to the left.
    ring, small = np.exp(-np.square((far-96)/2.2)), np.exp(-np.square((far-84)/5))
    ticks = np.exp(-np.square((far-88)/5))*(np.abs((angle+6) % 12-6)*far < 90)*(np.abs(angle) < 109)
    green = small*(np.abs(angle+66) < 12)
    say = {on: words("SHIFT NOW" if on else "WAIT FOR THE GREEN", 22, 26, 2) for on in (False, True)}
    for n in range(round(seconds*RATE)):
        t, gear = n/RATE, 1
        length, since = 1.5, t
        while since >= length:                                       # Each gear takes longer than the one before.
            since, gear, length = since-length, gear+1, length*1.15
        turns = 100-172*step(since, 0, length)**.8
        needle = np.exp(-np.square(far*np.sin(np.radians(angle-turns))/1.8))*(np.cos(np.radians(angle-turns)) > 0)*(far < 90)
        now = abs(turns+66) < 12
        rgb = (.03+.3*ring+.6*ticks)[:, :, None]*np.array([.6, .85, 1], np.float32)
        rgb = rgb+(green*(.5+.8*now))[:, :, None]*np.array([.2, 1, .35], np.float32)+needle[:, :, None]*np.array([1, .3, .2], np.float32)
        rgb += words(str(gear), 60, 160)*.9+say[now]*np.array([.4, 1, .5] if now else [.8, .8, .85], np.float32)
        yield shaded(glow(rgb), t, seconds)


def slide(seconds):
    """The lesson for the drift track: a bend from above, a car across it, and its marks."""
    y, x = np.mgrid[:HIGH, :WIDE].astype(np.float32)
    away = np.hypot((x-WIDE/2)/1.05, (y-236))
    lane = (away > 92) & (away < 176)
    kerb = (np.abs(away-90) < 3) | (np.abs(away-178) < 3)
    striped = np.floor(np.degrees(np.arctan2(y-236, x-WIDE/2))/4) % 2
    random = np.random.default_rng(4)
    floor = (.035+.09*lane+.012*random.random((HIGH, WIDE)))[:, :, None]*np.ones(3, np.float32)
    floor[kerb] = np.where(striped[kerb][:, None], [.85, .85, .85], [.8, .1, .1])
    marks = Image.new("L", (WIDE, HIGH))
    pen, last = ImageDraw.Draw(marks), None
    say = words("HOLD IT SIDEWAYS", 22, 26, 2)
    for n in range(round(seconds*RATE)):
        t = n/RATE
        turn = np.radians(200-220*t/seconds)
        middle = np.array([WIDE/2+1.05*134*np.cos(turn), 236-134*np.sin(turn)])
        nose = turn-np.pi/2+.75*step(t, .3, 1.1)*(1-step(t, seconds-1, seconds-.4))
        ahead, right = np.array([np.cos(nose), -np.sin(nose)]), np.array([np.sin(nose), np.cos(nose)])
        wheels = [middle-13*ahead+7*sign*right for sign in (-1, 1)]
        if last is not None:
            for old, new in zip(last, wheels):
                pen.line((*old, *new), 150, 4)
        last = wheels
        rgb = floor*(1-.8*np.asarray(marks, np.float32)[:, :, None]/255)
        car = Image.fromarray((255*np.clip(rgb, 0, 1)).astype(np.uint8))
        brush = ImageDraw.Draw(car)
        for (front, back, wide), ink in (((22, -21, 10), (236, 178, 40)), ((9, 2, 8), (20, 30, 44)), ((-7, -13, 8), (20, 30, 44))):
            brush.polygon([tuple(middle+a*ahead+b*right) for a, b in ((front, -wide), (front, wide), (back, wide), (back, -wide))], fill=ink)
        for sign in (-1, 1):
            brush.ellipse((*(middle-21*ahead+6*sign*right-2), *(middle-21*ahead+6*sign*right+2)), fill=(255, 60, 50))
            brush.ellipse((*(middle+22*ahead+6*sign*right-2), *(middle+22*ahead+6*sign*right+2)), fill=(255, 250, 220))
        yield shaded(glow(np.asarray(car, np.float32)/255+.9*say), t, seconds)


# ------------------------------------------------------------------- sound

def score(seconds, tempo, chords, drums=True, tune=()):
    """A few bars for a movie, which end with it."""
    play = band.Band(tempo, max(1, round(seconds*tempo/240-.3)), 7)
    for bar in range(play.bars):
        chord = chords[bar % len(chords)]
        if drums:
            band.drums(play, bar, "9.....7.9.......", "....9.......9..3", "8.5.8.5.8.5.8.55")
        play.play("bass", 16*bar, play.note(band.bass, chord[0][:-1]+"1", 14, 500, .7))
        for i, note in enumerate(chord):
            play.play("pads", 16*bar, play.note(band.saws, note, 16, 1500, 2.), side=.6*(i-1))
        for i, note in enumerate(tune):
            play.play("tune", 16*bar+2*i, play.note(band.bell, note, 6), side=.4*(-1)**i)
    play.room("pads", .4)
    pcm = play.mixed(**{name: dict(kick=1., snare=.7, hat=.2, bass=.9, pads=.6, tune=.35)[name] for name in play.tracks})
    pcm = np.pad(pcm, ((0, max(0, round(seconds*SAMPLES)-len(pcm))), (0, 0)))[:round(seconds*SAMPLES)]
    pcm[-SAMPLES//2:] *= np.linspace(1, 0, SAMPLES//2)[:, None]
    return pcm


NIGHT, DAWN, NEON = ((.05, .1, .26), (.5, .75, 1.)), ((.5, .2, .16), (1., .7, .5)), ((.28, .06, .3), (.9, .5, 1.))
MINOR = ("E3", "G3", "B3"), ("C3", "E3", "G3"), ("D3", "F#3", "A3")


def movies():
    """All of them, one by one. The events are those of demo.career()."""
    yellow, red, blue = tail((214, 158, 30)), tail((176, 26, 34)), tail((36, 84, 190))
    town = {name: Street(seed, *colors) for seed, (name, colors) in enumerate(dict(night=NIGHT, dawn=DAWN, neon=NEON).items())}
    yield Movie("Nobody Pictures", logo(3), score(3, 90, (("E3", "B3", "E4"),), False, ("E5", "B5", "E6")), "start")
    yield Movie("Night Loop", ride(6, town["neon"], ((yellow, 1.8, 15, 7), (blue, -2.6, 34, 9)), 38, "NIGHT LOOP", "A CITY THAT DOES NOT EXIST"),
                score(6, 172, MINOR, True, ("B4", "E5", "G5", "E5")), "start")
    yield Movie("The Only Car in Town", ride(3, town["dawn"], ((red, 0, 9, 13),), 12, sway=.4), score(3, 100, MINOR[:1], False), scenes=((0, "before"),))
    yield Movie("Keys in Hand", ride(3, town["dawn"], ((yellow, 0, 30, 6.5),), 30), score(3, 128, MINOR[1:], True), scenes=((0, "won"),))
    yield Movie("Noodles Again", ride(3, town["night"], ((red, -2, 8, 40), (blue, 2.5, 12, 60)), 8, sway=.3), score(3, 80, MINOR[2:], False),
                scenes=((0, "lost"), (1, "lost")))
    yield Movie("Open All Night", ride(3, town["night"], ((blue, 5.6, 26, 5),), 7, sway=.2), score(3, 92, MINOR, False, ("G5", "D5", "B4")), "shop")
    yield Movie("Shift in the Green", dial(5), score(5, 140, MINOR[:2], True), "drag")
    yield Movie("Hold It Sideways", slide(4), score(4, 150, MINOR[1:], True), "drift")
