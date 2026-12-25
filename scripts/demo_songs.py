# SPDX-License-Identifier: Apache-2.0
"""Made-up songs, so that the music can be heard without game data. A few lines of notes and some arithmetic play them."""
import numpy as np

from songbank import RATE, Song

NAMES = "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"


def pitch(note):
    """The frequency of a note such as A4."""
    return 440*2**((NAMES.index(note[:-1])+12*int(note[-1])-57)/12)


def shaped(pcm, gain):
    """The sound through a filter. gain says how much of each frequency passes."""
    size = len(pcm)
    f = np.fft.rfftfreq(size, 1/RATE)
    return np.fft.irfft(np.fft.rfft(pcm, axis=0).T*gain(f), size).T


def below(edge, steep=4):
    return lambda f: 1/(1+(f/edge)**steep)


def above(edge, steep=4):
    return lambda f: (f/edge)**steep/(1+(f/edge)**steep)


def fade(seconds, half, attack=.003):
    """A note that loses half of its height in this time, over and over, and ends without a click."""
    t = np.arange(int(seconds*RATE))/RATE
    return np.minimum(1, t/attack)*.5**(t/half)*np.minimum(1, (seconds-t)/min(.02, seconds/4))


def wave(f, seconds, edge, odd=False, late=0.):
    """A saw, or a square with only odd harmonics, through a low filter. Every harmonic lies below half the rate."""
    n = np.arange(1, max(2, int(.45*RATE/f)))
    heights = (1/n)*(n % 2 if odd else 1)*below(edge)(n*f)
    turn = np.fft.irfft(np.concatenate(([0], -1j*heights*2048))[:2049], 4096)
    at = (f*np.arange(int(seconds*RATE))/RATE+late) % 1*4096
    return np.interp(at, np.arange(4097), np.append(turn, turn[0]))


class Band:
    """What everybody plays, bar by bar. A step is a sixteenth of a bar."""
    def __init__(self, tempo, bars, seed):
        self.step = 15/tempo
        self.random = np.random.default_rng(seed)
        self.bars, self.tracks, self.notes = bars, {}, {}
        self.size = int((16*bars*self.step+1.5)*RATE)

    def play(self, track, step, pcm, loud=1., side=0.):
        """Add a sound. side goes from -1 on the left to 1 on the right."""
        bus = self.tracks.setdefault(track, np.zeros((self.size, 2)))
        at = int(step*self.step*RATE)
        pcm = pcm[:self.size-at]
        for ear, share in enumerate((np.cos((side+1)*np.pi/4), np.sin((side+1)*np.pi/4))):
            bus[at:at+len(pcm), ear] += loud*share*(pcm if pcm.ndim == 1 else pcm[:, ear])

    def note(self, how, *key):
        """The sound for a note. Most of them come more than once."""
        if (how, *key) not in self.notes:
            self.notes[how, *key] = how(self, *key)
        return self.notes[how, *key]

    def duck(self, *tracks, depth=.6):
        """These tracks step back for the kick on every beat."""
        t = np.arange(self.size)/RATE % (4*self.step)
        for track in tracks:
            self.tracks[track] *= (1-depth*np.exp(-t/.07))[:, None]

    def room(self, track, share, seconds=1.2):
        """A track gets the echo of a room, which differs from ear to ear."""
        t = np.arange(int(2*seconds*RATE))/RATE
        echo = shaped(self.random.normal(0, 1, (len(t), 2)), below(4500))*(10**(-3*t/seconds)*(t > .012))[:, None]
        echo /= np.sqrt(np.square(echo).sum(0))
        size = 1 << int(np.ceil(np.log2(self.size+len(t))))
        wet = np.fft.irfft(np.fft.rfft(self.tracks[track], size, axis=0)*np.fft.rfft(echo, size, axis=0), size, axis=0)[:self.size]
        self.tracks[track] += share*wet

    def delay(self, track, steps, share):
        """Echoes that jump from side to side."""
        late, bus = int(steps*self.step*RATE), self.tracks[track]
        for n in range(1, 5):
            bus[n*late:] += share**n*self.tracks[track][:-n*late, ::-1 if n % 2 else 1]*(1 if n == 1 else .8)

    def mixed(self, loud=.24, **levels):
        """All tracks together, with these levels for their loud parts. What is too high for the numbers is bent instead of cut."""
        total = np.zeros((self.size, 2))
        for track, bus in self.tracks.items():
            quiet = np.square(bus).sum(1).reshape(-1)[:self.size//2205*2205].reshape(-1, 2205).mean(1)
            total += bus*levels[track]/np.sqrt(np.quantile(quiet, .9)+1e-12)
        end = int(1.4*RATE)
        total[-end:] *= np.linspace(1, 0, end)[:, None]
        total *= loud/np.sqrt(np.quantile(np.square(total[:self.size//2205*2205]).mean(1).reshape(-1, 2205).mean(1), .9))
        return 31000*np.tanh(1.15*total)


# ------------------------------------------------------------- instruments

def kick(band, low=48, high=170, half=.075):
    t = np.arange(int(.34*RATE))/RATE
    body = np.sin(2*np.pi*(low*t+(high-low)*.03*(1-np.exp(-t/.03))))*fade(.34, half, .0005)
    return body+.35*shaped(band.random.normal(0, 1, len(t)), above(2500))*fade(.34, .003, .0002)


def snare(band, tone=190, half=.045):
    t = np.arange(int(.3*RATE))/RATE
    hiss = shaped(band.random.normal(0, 1, len(t)), lambda f: above(1100)(f)*below(7500)(f))
    return .8*hiss*fade(.3, half, .0005)+.7*np.sin(2*np.pi*tone*t*(1+.25*np.exp(-t/.02)))*fade(.3, .03, .0005)


def clap(band):
    hiss = shaped(band.random.normal(0, 1, int(.26*RATE)), lambda f: above(900)(f)*below(5000)(f))
    late = [int(n*.011*RATE) for n in range(3)]
    return sum(np.concatenate((np.zeros(n), (hiss*fade(.26, .012 if i < 2 else .05, .0005))[:len(hiss)-n])) for i, n in enumerate(late))


def hat(band, half=.012):
    seconds = max(.05, 6*half)
    return shaped(band.random.normal(0, 1, int(seconds*RATE)), above(6500, 6))*fade(seconds, half, .0005)


def crash(band):
    return shaped(band.random.normal(0, 1, (int(1.6*RATE), 2)), above(3800, 3))*fade(1.6, .28, .001)[:, None]


def saws(band, note, steps, edge, half, apart=.006):
    """Several saws beside each other, a little out of tune and different for each ear."""
    seconds, f = steps*band.step, pitch(note)
    ears = [sum(wave(f*(1+apart*n), seconds, edge, late=band.random.random()) for n in tune) for tune in ((-1, -.3, .5), (-.6, .2, 1))]
    return np.column_stack(ears)*fade(seconds, half, .006)[:, None]


def bass(band, note, steps, edge, half=.5, odd=False):
    """The low end is in the middle."""
    seconds, f = steps*band.step, pitch(note)
    bright = wave(f, seconds, edge, odd)*fade(seconds, half*.3)+wave(f, seconds, edge/4, odd)*fade(seconds, half)
    return np.tanh(1.6*(bright+.8*np.sin(2*np.pi*f*np.arange(len(bright))/RATE)*fade(seconds, half)))


def reese(band, note, steps, edge):
    """Two saws that beat against each other."""
    seconds, f = steps*band.step, pitch(note)
    both = wave(f*.992, seconds, edge)+wave(f*1.008, seconds, edge, late=.5)
    return np.tanh(1.8*both+np.sin(2*np.pi*f*np.arange(len(both))/RATE))*fade(seconds, 2.)


def guitar(band, note, steps, muted):
    """The root, the fifth and the octave through an amplifier that is much too loud, once for each ear."""
    seconds, f = steps*band.step, pitch(note)
    ears = []
    for _ in range(2):
        strings = sum(wave(f*k*(1+band.random.normal(0, .0015)), seconds, 2600, late=band.random.random()) for k in (1, 1.4983, 2))
        strings *= fade(seconds, .05 if muted else .9, .002)
        ears.append(np.tanh(7*strings+.4)-np.tanh(.4))
    return shaped(np.column_stack(ears), lambda f: above(95, 3)(f)*below(3300, 5)(f)*(1+.9/(1+((f-1700)/600)**2)))


def keys(band, note, steps, bright=1.2):
    """An electric piano: a sine whose phase another one bends."""
    seconds, f = steps*band.step, pitch(note)
    t = np.arange(int(seconds*RATE))/RATE
    return np.sin(2*np.pi*f*t+bright*np.exp(-t/.25)*np.sin(2*np.pi*f*t)+.25*np.exp(-t/.05)*np.sin(2*np.pi*14*f*t))*fade(seconds, .45)


def bell(band, note, steps):
    seconds, f = steps*band.step, pitch(note)
    t = np.arange(int(seconds*RATE))/RATE
    return np.sin(2*np.pi*f*t+1.6*np.exp(-t/.4)*np.sin(2*np.pi*3.5*f*t))*fade(seconds, .3)


def drums(band, bar, kicks="", snares="", hats="", hit=snare, loud=1., swing=0.):
    """A bar of drums. Each word has a character for each step: a digit says how loud it is up to nine."""
    for track, word, how in (("kick", kicks, kick), ("snare", snares, hit), ("hat", hats, hat)):
        for step, c in enumerate(word):
            if c.isdigit():
                band.play(track, 16*bar+step+swing*(step % 2), band.note(how), loud*int(c)/9, .3*(step % 4 == 2) if how is hat else 0)


# ------------------------------------------------------------------- songs

def night_shift():
    """Drum and bass in E minor."""
    band = Band(172, 40, 1)
    roots, chords = ("E2", "E2", "C2", "D2"), (("E4", "G4", "B4"), ("E4", "G4", "B4"), ("E4", "G4", "C5"), ("F#4", "A4", "D5"))
    tune = "B4", "E5", "G5", "E5", "F#5", "D5", "B4", "D5"
    for bar in range(40):
        part, full = bar//8, bar >= 8 and bar//8 != 3
        drums(band, bar, "9.........9....." if full or bar >= 4 else "", "....9..2.2..9..3" if full else "", "7.5.7.5.7.5.7.55")
        if bar % 8 == 0 and bar:
            band.play("crash", 16*bar, band.note(crash))
        if bar >= 4:
            for at, long in ((0, 6), (6, 4), (10, 6)):
                band.play("bass", 16*bar+at, band.note(reese, roots[bar % 4], long, 900 if at == 6 else 380))
        for at in (0, 3, 6, 11) if full else (0, 6):
            for n, note in enumerate(chords[bar % 4]):
                band.play("stabs", 16*bar+at, band.note(saws, note, 3, 2600, .09), side=.5*(n-1))
        if part in (2, 3, 4):
            for n in range(8):
                band.play("tune", 16*bar+2*n, band.note(bell, tune[(n+3*(bar % 4)) % 8], 6), .7+.3*(n % 2 == 0), .4*(-1)**n)
    band.delay("stabs", 3, .4)
    if "tune" in band.tracks:
        band.room("tune", .5)
    band.room("snare", .2, .6)
    return band.mixed(kick=1., snare=.8, hat=.22, crash=.3, bass=.95, stabs=.5, tune=.42)


def redline():
    """Rock in E."""
    band = Band(148, 32, 2)
    riff = (("E2", 0, 3, 0), ("E2", 3, 1, 1), ("E2", 4, 1, 1), ("G2", 5, 3, 0), ("E2", 8, 1, 1), ("E2", 9, 1, 1), ("A2", 10, 3, 0), ("G2", 13, 3, 0))
    hook = (("C2", 0, 8, 0), ("G2", 8, 8, 0)), (("D2", 0, 8, 0), ("A2", 8, 8, 0))
    solo = "E4", "G4", "A4", "B4", "D5", "B4", "A4", "G4"
    for bar in range(32):
        verse = bar//8 in (0, 2) or bar >= 28
        lines = riff if verse else hook[bar % 2]
        if bar >= 2:
            drums(band, bar, "9..6..9.9..6..9." if verse else "9...9.9.9...9.9.", "....9.......9..." if bar % 8 != 7 else "....9...9.9.9999", "8.6.8.6.8.6.8.6.")
        if bar % 8 == 0 or not verse and bar % 4 == 0:
            band.play("crash", 16*bar, band.note(crash))
        for note, at, long, muted in lines:
            band.play("guitar", 16*bar+at, band.note(guitar, note, long, muted))
            band.play("bass", 16*bar+at, band.note(bass, note[:-1]+str(int(note[-1])-(note[:-1] in "GAB")), long, 700))
        if bar//8 == 3 or bar//8 == 1:
            for n in range(8):
                band.play("solo", 16*bar+2*n, band.note(guitar, solo[(n*(3 if bar % 2 else 1)+bar) % 8], 2, 0), .8)
    band.room("solo", .5)
    band.room("snare", .35, .7)
    return band.mixed(kick=.85, snare=.85, hat=.18, crash=.4, guitar=1., bass=.7, solo=.45)


def wet_asphalt():
    """Techno in A minor, with a bass that opens and closes."""
    band = Band(134, 32, 3)
    line, chords = "A1 A1 A2 A1 C2 A1 G2 A1 A1 E2 A1 A2 A1 D2 C2 G1".split(), (("A3", "C4", "E4", "G4"), ("F3", "A3", "C4", "E4"), ("D3", "F3", "A3", "C4"), ("E3", "G3", "B3", "D4"))
    for bar in range(32):
        full = bar >= 4 and bar//4 != 4
        drums(band, bar, "9...9...9...9..." if full else "", "....9.......9..." if bar >= 8 else "", "..8...8...8...83" if bar >= 2 else "", clap)
        if bar % 8 == 0:
            band.play("crash", 16*bar, band.note(crash))
        edge = [500, 800, 1300, 2100, 3200, 2100, 1300, 800][bar//2 % 8]
        for step, note in enumerate(line):
            if step % 4 or not full:
                band.play("bass", 16*bar+step, band.note(bass, note, 1.4, edge+300*(step % 3), .12, True), .8+.2*(step % 3 == 0))
        if bar >= 8:
            for n, note in enumerate(chords[bar//2 % 4]):
                band.play("pads", 16*bar, band.note(saws, note, 16, 900, 4.), side=.6*(n-1.5)/1.5)
        if bar >= 12:
            for at, note in ((0, 0), (3, 2), (6, 3), (10, 1), (12, 2)):
                band.play("tune", 16*bar+at, band.note(saws, chords[bar//2 % 4][note][:-1]+"5", 2, 3600, .08), side=.5*(at % 4 == 0)-.25)
    band.duck("bass", "pads")
    band.delay("tune", 3, .5)
    band.room("pads", .3)
    return band.mixed(kick=1., snare=.5, hat=.22, crash=.25, bass=.8, pads=.45, tune=.4)


def neon_idle():
    """A slow beat in C minor for the menu."""
    band = Band(92, 20, 4)
    chords = ("C4", "D#4", "G4", "A#4"), ("G#3", "C4", "D#4", "G4"), ("F3", "G#3", "C4", "D#4"), ("G3", "B3", "D4", "F4")
    tune = (("G5", 0, 3), ("D#5", 3, 3), ("F5", 6, 2), ("G5", 8, 5), ("C5", 14, 2)), (("D#5", 0, 4), ("C5", 4, 4), ("A#4", 8, 3), ("C5", 11, 5)), \
           (("G#5", 0, 3), ("G5", 3, 3), ("F5", 6, 2), ("D#5", 8, 6)), (("D5", 0, 4), ("F5", 4, 4), ("B4", 8, 7))
    for bar in range(20):
        drums(band, bar, "9.....7.9.7....." if bar % 2 else "9......7..9.....", "....9.......9..2", "8.6.8.638.6.8363" if bar >= 2 else "", clap, swing=.18)
        root = chords[bar % 4][0][:-1]+("2" if bar % 4 in (0,) else "1")
        for at, long in ((0, 6), (7, 3), (10, 5)):
            band.play("bass", 16*bar+at, band.note(bass, root, long, 260, .8))
        for at, long in ((0, 7), (8, 2), (11, 5)):
            for n, note in enumerate(chords[bar % 4]):
                band.play("keys", 16*bar+at+.1*n, band.note(keys, note, long), side=.5*(n-1.5)/1.5)
        if bar >= 4:
            for note, at, long in tune[bar % 4]:
                band.play("tune", 16*bar+at, band.note(bell, note, long+2), side=.25)
    band.delay("tune", 3, .35)
    band.room("keys", .3)
    band.room("tune", .4)
    return band.mixed(kick=1., snare=.55, hat=.2, bass=1., keys=.55, tune=.3)


def slow_lane():
    """House in D minor for the menu."""
    band = Band(120, 24, 5)
    chords = ("D3", "F3", "A3", "C4"), ("A#2", "D3", "F3", "A3"), ("G2", "A#2", "D3", "F3"), ("A2", "C#3", "E3", "G3")
    for bar in range(24):
        chord = chords[bar//2 % 4]
        drums(band, bar, "9...9...9...9..." if bar >= 4 else "", "....9.......9..." if bar >= 8 else "", "..7...7...7...74" if bar >= 2 else "", clap)
        for n, note in enumerate(chord):
            up = note[:-1]+str(int(note[-1])+1)
            band.play("pads", 16*bar, band.note(saws, up, 16, 1100, 3.), side=.7*(n-1.5)/1.5)
        for at in (2, 5, 8, 11, 14) if bar >= 4 else (2, 10):
            band.play("bass", 16*bar+at, band.note(bass, chord[0], 2, 600, .2))
        for at in range(0, 16, 3) if bar % 4 < 3 else range(0, 16, 2):
            note = chord[(at*5+bar) % 4]
            band.play("tune", 16*bar+at, band.note(saws, note[:-1]+str(int(note[-1])+2), 2, 2400, .07), side=.6*np.sin(at+bar))
    band.duck("pads", "bass", depth=.7)
    band.delay("tune", 3, .5)
    band.room("pads", .4)
    return band.mixed(kick=1., snare=.5, hat=.2, pads=.6, bass=.8, tune=.38)


SONGS = (night_shift, "Night Shift", "The Made-Ups", False), (redline, "Redline (Long Gear)", "Two Stroke & the Oilers", False), \
        (wet_asphalt, "Wet Asphalt", "Cardboard City", False), (neon_idle, "Neon Idle", "Parking Lot Trio", True), \
        (slow_lane, "Slow Lane", "The Made-Ups", True)


def songs():
    """All of them, one by one."""
    for play, title, artist, menu in SONGS:
        yield Song(play(), title, artist, menu)
