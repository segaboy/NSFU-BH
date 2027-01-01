# NSFU-BH engineering log

## 2027-01-01 / 0.33.0

### Streets as steep as they are

Up to 0.32.0 no street climbed by more than 7 percent, because the picture could not show more, and no
car ever left the road. The PC game has streets that fall by more than a quarter of their length, and ramps
that end in the air. Now the port has [both](jumps.md), and its cars fly.

| Question | Answer |
| --- | --- |
| How does a car fly? | It has a height above the line of the road and a speed up or down, and gravity takes from that. Nothing decides that a car should jump now. The road falls away below it, or it does not. Crests, ramps and gaps are all the same to it |
| Why does nobody turn over? | The driving model has two axles in the plane of the road. A car in the air keeps its way, and its nose follows that. The PC game rights no car either, it only damps the spin |
| What does a hill cost in a race? | The weight of the car works along the slope, for the rivals as well. In the race model the same drivers win on twelve roads with hills of up to 30 percent and with gaps as on level ones |
| How does slow motion leave the race alone? | A picture shows one of its two steps, and the other one comes with the next picture. The first try took a new look at the keys for each step, and the rivals planned at other times than without the camera. Now both steps of a pair share their keys and their plans, and the case `jump` compares the race value by value |
| Why did the first picture of a jump glow white? | The camera at the roadside stood so high that the halo of a street lamp filled it. It now stands 2.5 m above its usual height at most |
| What happens in a gap? | There is no road to come down on. 1.5 m below its edges the car is lost and goes on behind it, and the points for the time in the air are gone |

### How high is a street?

The data of the PC game has no height for a road. It has polygons, several above each other where
streets cross, and none where the line of a race cuts a corner. The old converter took the one
below the line and smoothed what was left over. With hills that is not enough: a wrong height is a wall
or a hole now. So `scripts/hills.py` [looks for the way](jumps.md#where-the-heights-come-from) along the
whole course that leaves out the least and jumps the least. Nine versions of it met the 40 courses of the
real game. What they got wrong is a made-up road in `tests/test_hills.py` now:

| What the way did | Why | Now |
| --- | --- | --- |
| It went down a lane beside a hole and came up again at its end | The lane was cheaper than the hole | Nobody goes lower than the lower end of a hole, and height costs, too |
| It ran along below the road | Metres left out under a surface cost nothing | They cost what lies close above them |
| The foot of a steep hill was a step of half a metre | A lower plate reaches below the hill, and the way stayed on that to its end | What it climbs more than the road in front of it costs 8 for each metre |
| Cars drove over a box on the street | Its ends are slopes of 26 percent and no walls, like a ramp | A box is level over most of its length, with the road below it. A ramp is not |
| It went down a lane that comes to lie under the line, while the road itself goes on 12 m to the left | It only looked that far to the side where nothing was closer | It looks to both sides everywhere |
| It left a complete road for a few metres | Two plates above each other, 8 m beside it, made the road count as covered | What covers a road lies above it. Each surface has its sides now |
| A ramp was no ramp any more | On one side its edge goes on flat for 3 m, and the slope counts from there | Cars fly from where the ramp stops climbing |
| Where two roads climb a hill side by side, it changed to the other one through a dip | Height cost nothing in the middle, and 3 for each metre beside it | It costs nothing beside a road in the middle either. To leave a road that goes on costs 5 |
| It followed a road that climbs away at one side, and came down from it at its end | The upper one of two levels went on as far as it could, and took the other one along | It does so in the middle only |
| It went down the lane at one side of a hole, though the road goes on at the other | Both begin at the same height, so they counted as one road, and its nearer side was the lane | What is not connected is not the same road |
| It crossed a long hole to a lower road, though the upper one begins sooner | Each metre of height across a hole had its price | Only what is steep costs there |
| A hole ended far behind the place where the road begins | The road comes from one side at a slant, and its edge is a little lower for a moment | It can be lower for 4 m |
| It went down to a road 12 m beside it, in small steps from one side to the other | No single step was higher than 45 cm | A hop to a road that is not connected costs as much as a step |

### What a hill looks like

The camera stood level, so a street that falls by 30 percent was out of sight behind its crest.
Now the camera tips with the road. The clouds, the towers and the ground at their feet lie on three other
chips and go along.

| Question | Answer |
| --- | --- |
| Why did cars shine through a hill? | The PowerVR draws them above everything that the PlayStation has drawn. A black sheet in front of them lets the street through there, so one hangs behind every crest. A test then found round hills without a sheet: behind them each row of the road lies only one pixel lower than the one before, and the sheet waited for two at once |
| Why did lamps shine on the way up to a crest? | Their light on the wet road is added when the street is finished, also where it lies behind the crest. The street program now remembers how high the nearer road reaches, and leaves it out |
| Was there room for it? | Not at first. The program for the look back has 28 bytes left. The rows of the road moved out of the ST018's own memory for that, into that of the ARM60 |
| What does it cost? | Nothing on a course without hills, which runs the same code as before. With hills the slowest frame of a race takes as long as without them |

### Light for every second picture

The check with a garage as heavy as the real one found two pictures of 33.5 ms, which is 0.2 ms too long, in the
first race of a career. A copy of BootHush that counts the cycles of each ARM60 instruction showed why. The player's car takes
18 ms of such a picture: 11 for the places of its points and 7 for their light. Every second picture also waits 2.8 ms
for the other processors, and those were the long ones.

So in these the car [keeps its light](bodywork.md#from-the-pc-game-to-the-board) for once. The slowest picture of that check now takes 30.4 ms. Two
runs with the same keys, one with each program, ended at the same place to the centimetre, and their pictures only
differ in how bright the shine on the car is.

### A film of the second minute

The jumps of the real courses come after one or two minutes, and a film began with power-on and ended after
one. BootHush can begin to record late since `48547fe`. `replay.py --from` [uses that](demo.md), and
`hub.py` prints both ends for a tour that takes longer than a minute.

## 2026-12-31 / 0.32.0

### Smoke, bangs and a purge

A car could slide through a whole bend and left nothing but a thin haze behind its tyres. Now
they [smoke](handling.md#smoke), at the start those of the rivals too. The exhaust bangs when the
engine comes up again, and the nitrous can go off before GO.

| Question | Answer |
| --- | --- |
| When is there smoke? | re-nfsu has read this out of the PC game: from which slip on, how much, and that it grows in four steps of time. The slip itself is the port's own, because its driving model has two axles and no single wheels |
| How can smoke lie on a car? | The PowerVR draws the cars above everything that comes from the PlayStation, so that smoke is always behind them. The Saturn's VDP1 lies above the cars. It draws those clouds once more that are between the car and the camera |
| Why do these consist of dots? | The VDP1 can make a pixel half clear, not more and not less. So a cloud that gets thinner has fewer dots |
| What went wrong? | The smoke of the rivals stood beside them, because the table of the lens ends at 13 metres. And a purge that rose above the horizon had a black edge there. The sky is on two other chips, and it shines through only where the PlayStation has drawn nothing at all. Now no cloud goes above the horizon |
| What does it cost? | 1.4 ms in a picture full of smoke, and a quarter of a millisecond on average. The first version took 2.3 |

### The blur at speed

At 250 km/h the walls went by as sharp as in a photograph, and it did not feel like 250. Now the city
[smears](city.md#the-blur-at-speed) from about 125 km/h on, and the cars stay sharp. SPEED BLUR among the
instruments turns it off.

| Question | Answer |
| --- | --- |
| How can the board do that? | The PlayStation's GPU has its picture in the same memory as its textures, and mixes two colors half and half. So it draws the finished street over itself, a little larger, once to three times |
| Why did trees and signs get green lines? | The mark that an average needs also marked the pictures of the walls that the ST018 sends at the start of a frame. Now the ST018 turns it on behind them, with a word from the ARM60 |
| Why did the skyline go dark? | The chip reads what it has just drawn. Next to the last house of a street a dark trail ran to the edge of the picture. Above the middle every pixel now reads from a line below that is still to be drawn |
| Why did the road get darker? | An average drops the half of an odd sum, with each layer once more. Two tables of colors add that up front, and the same tables give the black parts of a wall the color of the sky, which shone through them before |
| What does it cost? | 0.7 to 1 ms at speed, and 1.8 at most. BootHush took 18 percent longer for a fast race with it, and draws such layers in whole lines since `59b7884`, so that is gone |

The first film also showed street lamps that turned into dull brown balls as soon as they left the middle. The
blur had moved them up by six lines. It is half as many now, the least that the rule above allows.

### 0.31.0 with the game data

0.31.0 has met the data of the PC game and is the first version since 0.25.0 that passes everything with
it: all 59 cases of the menu check and all 52 courses, without a late frame. The slowest one takes 29 ms.
The test driver comes first on 51 courses. Covers, rankings, magazines, credits, records, players and
sparks needed no repair in the game. Four faults were in the check:

| What it said | What was wrong |
| --- | --- |
| A cover says C where an O belongs | The letters of the PC game are wider than the step from one to the next. So the O had ink of its neighbour. Such pixels do not count any more, and the check gives up rather than guess when the rest does not tell two letters apart |
| There are sparks without a wall | The car without a wall went straight on into one at the end of its drive. This drive is shorter now and fails when it touches anything |
| TRACK RECORD BEATEN is missing | The board notes the times of its first 1,024 frames only. A longer run could end while a picture was half drawn, and nobody noticed. The check now works out when the last frame came |
| No page of the rankings is without a place | A real career has a place on every page earlier than the made-up one. The check now goes back to an earlier day of it |

Its films showed three small faults of the game, which are repaired here. The options of a pause push the
car aside, and every spark that was in the air drew a long line to the place where it had been. While the
game of another player loaded, the name beside LOADING was that of the player before. And then the street
stood empty for most of a second before the car came. Now LOADING stays until it is there. The cases
`sparks` and `players` look at all of it.

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 59 cases | All pass. The slowest frame takes 27.2 of 33.3 ms. The script then learned what is told above, and the 13 cases that this touches passed once more |
| `check_hub.py` on the heavy garage, 28 cases | All pass. The slowest frame takes 32.5 ms, in a race with the car on loan |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.31.0, and no late frame. The slowest one takes 27.8 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 659 in 82 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip |

The case `smoke` lets off nitrous before GO, starts, rolls, slides and brakes, and looks for the clouds
in the lists of both chips. The case `speed blur` drives the same race with and without it: the same
picture at 77 km/h, and at 153 km/h half of the edges at the sides of the street are gone.

## 2026-12-31 / 0.31.0

### Everybody has a game of their own

Until 0.30.0 a second person at the game went on with the money, the cars and the keys of the
first one. Now up to eight [players](menu.md#players) have a career, cars, records and options of
their own, and the game begins with the question who is here.

| Question | Answer |
| --- | --- |
| Where are eight careers kept? | In one save file. The package says which piece of the 3DO's memory goes into it, so this needs no new board. The piece has nine pages of 4 KiB now: one for each player, and one for whoever plays |
| Why a page more than there are players? | The programs read and write the same address as before, whoever plays. When another player is picked, the two pages change places, and the program of the race starts again as if the power had just come on |
| What becomes of a save file from before? | BootHush refuses a file of another size. `saves.py` takes it along, and its player gets the first page |
| Can two players have the same name? | No. The rankings and the results tell them apart by it |

### Sparks

A car that rubbed along a wall lost speed and scraped, but there was nothing to see. Now
[sparks](handling.md#sparks) fly from the place that touches, and out of hard hits.

| Question | Answer |
| --- | --- |
| When do they fly? | The PC game has a table with the speeds and the impulses for each surface, and re-nfsu can read it. It does not draw sparks yet, so their number and flight are the port's own |
| How does the board draw them? | The PlayStation's GPU has no lines here, and nothing that shines through except the soft patches of the lamps. Each spark is a triangle of a few dots, from its last place to its present one. Two of the patches are its light |
| Why were they hard to see at first? | They were dark orange, two dots thick and gone behind the car too soon. A film showed it. Now there are three to seven in each step, and they begin in white |
| What do they cost? | Two milliseconds of a picture when the air is full of them, measured on the same drive with and without them |

### Pictures that came too late

A build of 0.29.0 with the owner's game data had a late frame on two pages of the garage: the
neon lights in the career's shop, and the paints that are still locked there. A check of the
colours for single parts failed too. The made-up game had shown none of this.

| Question | Answer |
| --- | --- |
| Why not? | It was too light. Its cars have about 1,100 points in the showroom, and the converter allows about 1,400. Its page with the paints shows 71 colours, and the tables have room for 192. `demo_heavy.py` now makes a [heavy garage](demo.md#a-heavy-garage) with all of that, and there the same two cases came late |
| What took so long? | The page with the colours. For each of its cells the program looked for the group again, whether the colour is locked and whether the car wears it. Now it does that once for each group. The slowest frame of that page fell from more than 33 to 27.3 ms on the heavy garage |
| Was anything else close? | Two single frames. A picture with vinyls and the paint below it change together, and the paint alone took five milliseconds. The menu now mixes it before, in the time that its frames have left. The other one was the first frame of a magazine's cover, where the car now comes in two steps. On the heavy garage they fell from 31 to 25.5 and from 33 to 16.4 ms |
| Why did the check of the colours fail? | It compared the spoiler with the colour that a paint has from the front. A gloss paint can have another one from the side, which no made-up paint had. The check now works out both, and some made-up paints have a second hue |
| What else did the real career show? | After the prizes every open event may ask for stars, so the tour for the film buys what it takes. And a car may still be in the same gear after three seconds of throttle, so the check of the pause waits until it changes up |

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 57 cases | All pass. The slowest frame takes 26.3 of 33.3 ms |
| `check_hub.py` on the heavy garage, 26 cases of the garage | All pass. The slowest frame takes 32.0 ms, in a race with the car on loan |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.30.0, and no late frame. The slowest one takes 27.3 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 649 in 80 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip |

The two new cases let two people share a game, one of whom gets deleted at the end, and lean a car
on a wall.

Two mistakes came up on the way. On the heavy garage the check stopped one race while the last
picture was still being drawn, because that one took longer than any before, and so it missed a
marker beside the car. It waits longer now. And `hub.py` left out the last word of the menu's
session, which tells the next program that another player is here. That memory is empty when the
power comes on, so no race showed it, but the test that compares the builder with the guest did.
After both repairs that test and the cases that use these words passed again.

## 2026-12-31 / 0.30.0

### The papers of the career

The PC game writes about its player: in rankings, in magazines with the player's car on the cover,
and with a record to beat on every track. Until 0.29.0 the port had none of this. Its player had no
name either, and nobody was told who made the game. Here are [the pages](papers.md).

| Question | Answer |
| --- | --- |
| How can the name of a magazine lie in front of the car? | On this board the cars are always in front of the PowerVR2's picture. A mask of 512 by 512 bits lies over them, nearer than the car and in black, and black is clear on that layer. So the car gets holes, and the finished cover shows through |
| Where does the car on it come from? | It is the one of the showroom with all that it wears. A photographer kneels and leans, and the turntable cannot. So the ARM60 places the points with a whole matrix, once for each cover |
| Is there room for a cover in the video memory? | No. It borrows the places of four rivals, who are not in the picture then, and they come back from the disc behind the page |
| Who decides that a magazine comes? | The guest, each time the map of the career opens and right after a record. The converter has the same rules in Python, and a test compares both over 600 random careers |
| Why does each magazine always look the same? | The PC game throws dice for the background, the photo and the camera, and keeps the car as it was on that day. The save file has 4 KiB, which is too little for a car on each of 23 covers. So the converter picks one look for each and takes care that they differ |
| How does a check read a page? | From now on `check_hub.py` finds the letters in the picture of the board and compares them with the names that belong there |

A record only counts on the hardest level, as in the PC game: hard in the career, and against Pro
rivals in a quick race.

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 55 cases | All pass. The slowest frame takes 26.3 of 33.3 ms. Two cases first failed because the check still counted the rows of the older, shorter pages. It has learned the new ones, and both cases ran again on the same build |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.29.0, and no late frame. The slowest one takes 27.7 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 637 in 77 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip. The test of the field did not compile at first, because the pages bring functions that it never calls |

The six new cases type a name, turn the pages of the rankings, collect magazines, open covers,
wait for the credits to begin again, and beat a record by a sixtieth of a second.

The converter has only read made-up papers so far, in files like those of the PC game. The next
build with game data will show whether it finds the real ones.

## 2026-12-31 / 0.29.0

### An engine that follows the pedal

An engine of the PC game is four loops, and four more of its exhaust. Until 0.28.0 the port only
looked at how fast each loop turned and played the two around the speed of the engine. On the
throttle the exhaust grew louder, and that was all that the pedal did.

The banks of the engines know more. A small program lies in front of their sounds, and it has
eleven tables. No one has described them, but [their shape says what most of them are
for](sounds.md#the-curves-of-an-engine): which loops belong to the throttle, how loud they are at each
speed, when a fast one takes over from a slow one, and how fast they play.

| Question | Answer |
| --- | --- |
| Is that how the PC game does it? | It is the reading that explains eight of the tables without a contradiction. Nobody has confirmed it. The port does not know what two others are for, and leaves them out |
| Who blends the loops? | The ARM7 beside the sound chip, in steps of two milliseconds. The curves lie in the sound memory with the loops, 708 bytes for each engine |
| How does the converter know the speed of a loop? | All 32 loops of an engine play one note, so it looks for the note that fits all of them. Before, each recording had to agree with itself first, and two of the 16 most likely came out an octave wrong |
| Is the engine louder now? | About as loud as before near the redline, and up to 4 dB quieter between a third and half of it, where the curves say so |

### Light on rims

In the garage the rims of the real cars looked like brass from some angles. A rim is one picture on a
disc that is nearly flat. When the reflection of a street light lay on it, the spokes and the dark
between them had the same colour. [Most of the light only brightens the picture](looks.md#how-it-works)
now, and the dark stays dark. This holds for the cars of the race as well, also on board v19.

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 49 cases | All pass. The slowest frame takes 26.2 of 33.3 ms |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.28.0, and no late frame. The slowest one takes 27.1 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 598 in 75 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip |

Two of the tests failed at first, because they asked for the old behaviour. One had engines without
curves, and the other one wanted rims to gleam like bare pipes.

Nobody has listened to the new engines on the PC yet, and the converter has seen the curves of the
real ones only as printed tables.

## 2026-12-31 / 0.28.0

### Wide bodies

A wide body of the PC game is one model for the sides of a car, both bumpers and the skirts.
0.27.0 had none, neither in the garage nor on the car on loan.

| Question | Answer |
| --- | --- |
| Where does it lie? | In the place of the shell, which has [room for it](bodywork.md#from-the-pc-game-to-the-board). The places of the bumpers and the skirts stay empty as long |
| What about the wheels? | They stand further out under it. Two numbers in the block say how far, one for each axle. The race itself does not change |
| And vinyls and decals? | Both lie on it like on any car. A wide body can bring its own lines of the doors, and its sides have places of their own for the decals |
| Do old saves still fit? | A save file has the number of each part, and new parts in the list would shift the others. So the parts that a shop sells count from the front, and the wide bodies and unique parts from the back |

### Unique parts are prizes

The PC game keeps its best parts out of the shop. Some events of the career give one away, and the
player picks it. re-nfsu knows what these parts do to a car, but has no page for them yet.
Here is [the page](career.md#prizes).

| Question | Answer |
| --- | --- |
| Which event gives what? | The table of events in the player's own copy of the game names the parts and vinyls, next to the levels that the event puts into the shop |
| What does a unique engine do? | It adds to the level that the car has, whatever that is. The disc has a tune for each mix of parts, so each part that can be unique doubles the mixes. For a car they grow from half a megabyte to 16. Fitting a tune still reads two sectors |
| Where does the save keep them? | In two new words behind all others. An older save has zeros there. So its player still gets the prize of every event that is won, one after the other |
| What if the player's car has no such part? | Then the prize counts for the next one that has it. The same holds for a new car: it brings its own part of each kind that the player has won |
| How does one see vinyls that nobody has chosen yet? | They appear on the car one after the other, for three seconds each |

### What the films of a real game showed

A car of the made-up game has few parts and bright paint. The first films of the real cars showed four
faults. The made-up files have what causes them now, and each has its test.

| What one could see | Why | Now |
| --- | --- | --- |
| Lights of the street shone through small spots of dark cars | The PowerVR2 draws the cars into a layer above the street, and black is what one can see through there. A black paint in the shade came out as this black | No colour on a car is quite black any more, in the table of light and on the pictures of the parts |
| Wheels were too large, and their tyres shone like metal | A black disc closes the arch behind the original's wheels. It is larger than the tyre, and the converter measured the wheel by it | The disc does not count |
| Some taillights were one red bar | What surrounds the lamps names the same picture as the lamps do, but with a dark material | The dark material stays dark |
| Third brake lights were missing | A small piece that touches nothing else costs little, so the simplification took it away first | It comes back [with four corners](bodywork.md#from-the-pc-game-to-the-board). Some small pieces inside headlights are still left out |

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 49 cases | All pass. The slowest frame takes 26.2 of 33.3 ms |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.27.0, and no late frame. The slowest one takes 27.1 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 590 in 75 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip |

One of the 75 modules did not compile at first. It tests the rules of a race without a save file, and the
unique parts had no place in it.

## 2026-12-25 / 0.27.0

### A colour for single parts

The PC game's garage paints more than the car. The spoiler, the rims, the tip of the exhaust and the
brake calipers can each have a colour of their own. The rivals of the port have worn theirs since
0.22.0, because the converter bakes them into one picture. The player picks them on the
[page with the paints](looks.md#a-part-in-a-colour-of-its-own), so here the board has to do it.

| Question | Answer |
| --- | --- |
| Where are the colours? | In the list of parts, as one brand of paint for each kind of part. A spoiler takes the paints of the car |
| Which texels of a rim take paint? | The PC game has a mask for every rim. The converter packs it behind the picture, and a block of rims grows by 16 KB |
| Who mixes the picture? | The ARM60, in the time that the frames of the menu have left. The two colours become a table first, so a texel only needs three words out of it. 64 texels take a quarter of a millisecond at most |
| What does it cost in a race? | Nothing. The menu starts a race when the picture is complete |
| What is behind the spokes? | A brake disc and its caliper, wherever one can look through the rim. re-nfsu draws no brakes, so they are the port's own drawing. The caliper is dark at first, becomes iron with better brakes, and can have a paint then |
| And the engine? | The PC game sells paint for it as well. Nobody ever sees the engine here, so that paint is left out |

One thing went wrong on the way. The memory of the PVR2 only takes whole words of 32 bits. To test
one bit of such a word, the compiler read a single byte, and the board stopped with a fault as soon as
the car got better brakes. The word is `volatile` now, which keeps the compiler from doing that.

### What the real files taught the converters

The converters for bodies, rivals, vinyls, sounds and songs had only seen the made-up files. The first
build with a player's own game data showed what those lacked. The made-up files have most of it too now.

| What happened | Why | Now |
| --- | --- | --- |
| Two headlights stopped the build | Their texture repeats far more often than the converter allowed | Any finite place is good, every reader wraps it |
| The songs stopped it | None of them states its rate | The usual rate of their format holds, as for the other sounds |
| 71 rivals were left out | A nose that is narrow from above, a thin lip on a bumper and a slit behind a cab all counted as gaps in the shell | These shapes close, and the traffic has its own paint and windows |
| The vinyls did not fit | The shop has more of them for a car than the 255 that the list could hold | The list lies elsewhere and [holds 512](vinyls.md#memory) |
| There were holes beside some rear windows | On these cars the roof has the pillars too, but had to fit the budget of a small panel | Roof and shell share their budgets by their size. The sum is as before |
| The pitch of the engines hardly rose with their revs | All loops of an engine play one note in two octaves. The converter expected four speeds and spread them over as many octaves | Loops may [have the same speed](sounds.md#from-the-pc-game-to-the-board). The four recordings of an engine help each other, and the converter counts its cylinders |

On Windows two of the test programs also stopped in the middle of their input, because a C program
reads it as text there. They read bytes now. And one of the 20 cars, the Neon with better parts,
missed two limits of the driving test by a hair: how far a quarter of the stick moves a car in two
seconds, and how long a slide lasts under power. Its front wheels have to steer and to pull harder than
those of the cars from which these limits came, so the limits are a little wider now. The car drives as before.

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 47 cases | All pass. The slowest frame takes 26.3 of 33.3 ms |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.26.0, and no late frame. The slowest one takes 27.2 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 580 in 75 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip |

The build of the menu test did not end within its two minutes at first, because other programs kept the
machine busy. It has five minutes now, and alone it needs much less.

## 2026-12-25 / 0.26.0

### A race of your own

The page of the quick race had a track, its direction, laps and two skills. The PC game has more:
re-nfsu found a block of options for each kind of race in it, but does not use most of them yet.
Now the [page](menu.md#a-race-of-your-own) has laps, rivals, skill, traffic and catching up.

| Question | Answer |
| --- | --- |
| Where do they live? | In a word for each kind of event on the second part of the save page. Zero is the race that v19 has, so an old save file changes nothing, and every check against v19 still holds |
| How good is a Semi Pro? | `race_lab.py` raced its drivers over two laps of twelve made-up roads. The best rival takes 210.8 seconds on average in the Club, 200.4 as a Semi Pro and 187.4 as a Pro. The careful driver wins 8, 0 and 0 of 12 races, the average one 11, 10 and 2 |
| How can a [free run](events.md#free-run) go on for hours? | A race measures its way from the start in Q8 metres. Behind the line of a free run the street begins again: one lap less for the player, for the traffic and for the gates in the same step. So no number grows, except that of the laps |
| Does a [pause](menu.md#the-pause) change the race? | No. The same drive with a pause and a walk through its options ends on the same metre, at the same speed, with the same rivals beside it |
| When does a race count for the [statistics](menu.md#statistics)? | Once, at its end. The road counts also when the player leaves |

### A switch for every instrument

The PC game's pause has a switch for each of its instruments. The port had three, and the key **Q** for all of them.
Now there are [eight](menu.md#instruments). The corners move together: without the place the laps take its
seat, and without the clock the gates do.

One thing went wrong on the way. With the gauges off, the bars and lamps below the car stayed. They do not
come from the program that draws the dial, but from the Mega Drive's VDP, the PC Engine's and the
small consoles, each of which has a display of its own on this board. They follow the same switch now,
and `check_hub.py` compares their place in the picture as well.

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 45 cases | All pass. The slowest frame takes 26.1 of 33.3 ms |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.25.0, and no late frame. The slowest one takes 27.6 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 566 in 74 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip |

The test of the menu failed first, because its races are only four seconds long. On the first straight
a better rival is not faster yet, so that check drives longer now. Another one took a lamp that
flashes for an instrument, because one of its races began later than the others. Now they all
begin at the same time.

## 2026-12-25 / 0.25.0

### The first race of the story

The career used to begin with some cash and a first car, because the first event of the PC game
needs something that the port did not have: a car on loan with all that a tuner can put on it. Now
it begins with that race.

| Question | Answer |
| --- | --- |
| Which car is it? | The event has the key of one of the cars that the PC game has put together for its rivals. That one names each part by its key |
| How does the guest know these parts? | It does not. Each list of the menu's disc now keeps the key of every row while it is built. `scripts/loan.py` turns the keys into the numbers of a saved game, 16 words at the end of the career's table. From there on the car on loan is one that the player might have tuned |
| What if the disc lacks a part? | The car wears the stock one, and `hub.py` prints what is missing. For now that is a wide body, and rims or a spoiler in a colour of their own |
| Which parts does it have under the hood? | Stock ones, like in the PC game. The rivals take the performance of the player's car as always |
| And who loses? | Races again. re-nfsu shows its main menu, and says that nobody knows what the PC game does there. Here the page of the event opens again |

Three things changed on the way:

| Before | Now |
| --- | --- |
| A page asked for the difficulty and the first car at once | The first career begins with medium, and every briefing can change that. The next page only has the cars that the purse of the first race pays for |
| START OVER made the first car of the new career the one of the quick races | The quick races keep their own. A check goes back to the main menu and looks |
| The page of an event hides the car, because its map lies there | The first one shows the car on loan in the showroom instead of the map |

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 41 cases | All pass. The slowest frame takes 25.9 of 33.3 ms |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.24.0, and no late frame. The slowest one takes 27.2 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | 565 in 73 modules, all pass. 21 of them need game data or programs that this machine does not have, and skip |

Two tests of the disc failed first. Their stand-in for a package did not have the table of
paints that the car on loan needs. The builder itself was right.

## 2026-12-25 / 0.24.0

### The last four keys

A race of the PC game has twelve actions, and the port had eight of them. Board v22 has the
buttons for the others: hand brake, look back, camera and instruments. They have a key each on
the page of the controls, like the rest. A gamepad vibrates now.

| Question | Answer |
| --- | --- |
| What does the [hand brake](handling.md#the-hand-brake) do? | It locks the rear wheels, as in re-nfsu. A locked wheel pushes against the way it slides, so little is left that holds the rear of the car in a bend. In half a second it turns the synthetic car by 22 degrees where the pedal turns it by 7, and the car keeps 79 of its 90 km/h instead of 66. On a straight road it stops the car in 70 m, the pedal in 31 |
| Did the driving change without it? | No. The old and the new model give the same numbers for 2.4 million random steps with each of 15 cars |
| Who draws the street behind the car? | The ST018, like the one ahead. Its program fills its memory, so there are [two programs](city.md#the-look-back) from the same source, and 28 bytes of code exchange them. That takes 0.55 ms |
| What about writing? | A house shows its other end first, so its picture has to run the other way, or the shop signs would be mirrored. A board across the street must not do so. The converter marks these |
| Does looking back change the race? | No. The checks compare it with the race of the v19 package, value by value |
| When does the gamepad vibrate? | With hits, at the barrier, in a slide, with the hand brake and nitrous and in every shift. The PC game's own rules are not known, so these are the port's |

Three things went wrong on the way:

| Fault | Reason |
| --- | --- |
| The first look back from the far camera stopped the game after some seconds | The street program needs more stack than anyone thought, and wrote over the code that exchanges the programs. The comment in the build said 512 bytes at most. Counted again from the machine code it is 600, and 632 for the view back, and test drives reach just that. The older versions left 1,008 bytes for it, so nothing happened there. Now the stack has 736 bytes of its own between the program and that code, and a check looks at how far it goes |
| Behind a look back some walls ahead stayed dark for a moment, although their pictures were there | The program for the view ahead asked for whole sectors instead of single pictures. Now it looks at each panel, and a new test follows every picture through a drive with looks back |
| MIRROR OFF never hid the mirror, in 0.17.0, 0.22.0 and 0.23.0 | The race program has two routines for the mirror, one of them for a street with its walls, and only the other one asked for the choice. Both now ask the same function, and the check of the options looks at the picture of the mirror |

The converters give each car the places of its headlights, which glow in the view back, and a
front end from bumper to number plate that only the showroom had seen until now.

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 39 cases | All pass. The slowest frame of a race takes 26.1 of 33.3 ms |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways and as in 0.23.0, and no late frame. The slowest one takes 27.6 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | All pass. 21 of them need game data or programs that this machine does not have, and skip |

The check of the hand brake had to change on the way. It measured the slide behind the first
bend, where a car on full throttle slides anyway, so the hand brake seemed to do little. Now
it measures on the first straight.

## 2026-12-25 / 0.23.0

### A camera at the bumper

The PC game has three cameras, and the port had two of them. The third one looks from the
car itself. It is a choice on the options page, and in a pause **W** and **S** now go through
all three.

| Question | Answer |
| --- | --- |
| What does the street need for it? | The two others look over the car, so nothing on the road was ever nearer than three metres. This lens sees the road from 1.5 m on. The strips of road are a metre long there, and half the width of the road takes eight tiles instead of four, or the line in its middle would bend |
| What went wrong at first? | A black strip at the lower edge, because the program made the first strips short by their sector, and this lens has the car's own sector behind it. And a white flash for each lamp that went by: the GPU takes no corner far outside the picture, so the middle of the light moved to the middle of the road. Now a lamp fades within its last eight metres |
| How does it move? | With the car. The others look along the road, and one sees the car turn. From the bumper one sees the road turn, by seven pixels for each degree, and the nose dive when the car brakes |
| Is the car still there? | Its body, shadow and spray are not drawn. Its headlights still are, and other cars throw their shadows and lights on the road as before. The results show the car again |
| What does it cost? | Nothing. The ARM60 saves the 8.7 ms that it needs to turn the car, and the ST018 draws a little more road. Over 23 seconds of the same race a frame takes 17.1 ms on average instead of 19.3 |
| Did the other cameras change? | No. Recorded drives with both of them show the same 476 pictures as before, dot by dot |

A new menu check drives a race from the bumper and compares it with the v19 package, value by
value. `camera` films one with all three cameras.

### The movies of the PC game

The menu package now plays the [movies](movies.md) of the PC game: when it starts, in the
career, and from a list in the options.

| Question | Answer |
| --- | --- |
| Which part of the board plays them? | The PlayStation's motion decoder, which played the movies of its own games. BootHush had none until board v22, nor the direct memory access that feeds it and the video mode with 16.7 million colours |
| How large can a picture be? | Sony's manual gives the decoder 9,000 squares of 16 by 16 pixels in a second. That is 320 by 240 pixels at 30 pictures, with no time to spare. The movies have black bars above and below, so 224 lines are enough. Such a picture takes 31.1 of its 33.3 ms |
| Who unpacks them? | The R3000A, as in the PlayStation's games. The bits on the disc are codes of two to 22 bits, and the decoder wants whole words. One look into a table gives one or two codes. A made-up movie of noise has 22,000 codes in a picture, the most that the packer allows. Each one takes the R3000A 17 ms, and none is late |
| What did the R3000A do until now? | It plans the corners of the rivals in every second picture, and still has the same program for that. Only its wait for the next order now looks for a movie too, and races have the same results as before |
| Where is there room? | The R3000A used 256 bytes of its 2 MB. Now 1 MB is a ring for the drive, which holds two seconds of film. The two pages for the screen take the place of the street, so the menu draws its whole picture anew behind a movie |
| And the sound? | It goes the way of a [song](songs.md), through the drive, the ARM7 and the sound chip. It begins with the first picture, and both run at the same speed from there |
| What went wrong at first? | The first movie never began. The ARM60 waited until two pictures were ready, and the player keeps the second one until the first is on the screen |

Two new menu checks compare the pictures on the screen with an exact decoder, and the sound with
the disc. `movies` films the page and the beginning of a career.

The converter has seen made-up movies in the PC game's own file format, but not yet those of the
game.

### Checks

All of them ran on one build of the made-up game, without a display.

| Check | Result |
| --- | --- |
| `check_hub.py`, 37 cases | All pass. The slowest frame of a race takes 25.6 of 33.3 ms |
| `check_courses.py --menu`, seven courses from the launchers and again from the menu | The same place, time, hits and points on both ways, and no late frame. The slowest one takes 27.0 ms |
| `causal.py --fixture` | 40 of 40 processors change what the player sees or hears when they stop |
| Unit tests | All pass. 21 of them need game data or programs that this machine does not have, and skip |

One fault came up while the next version was written: MIRROR OFF on the options page never hid
the mirror, neither in this version nor in 0.17.0 and 0.22.0. The race program for a street
with its walls did not ask for the choice. The next version does.

## 2026-12-24 / 0.22.0

### The recordings of the PC game

The engine was one voice of a Mega Drive. The menu package now plays the PC game's own
[sounds](sounds.md) on the Dreamcast's sound chip, which BootHush models as a sample player
since board v21.

| Question | Answer |
| --- | --- |
| Why a new board? | The chip of board v20 was a tone generator with two channels. A frozen board does not change, so v21 has the real registers: 64 channels, plain and packed samples, loops, pitch, level and side. It is the first board with stereo sound |
| Who plays the sounds? | The ARM7 beside the chip. The ARM60 only says in every picture what should be heard, which takes 0.3 ms on average. Races have the same results as before, value by value |
| At which speed was each loop of an engine recorded? | The files do not say, and without it the loops cannot play side by side. The converter listens instead. The first attempt looked for lines at equal distances in the spectrum and was off by a simple ratio for four of ten calculated engines. The sound repeats after every ignition but also half between them if it is a multiple, so the second one asks where it does not repeat. 109 of 120 are right now, with noise as loud as the tones |
| Do 106 banks fit into 2 MiB? | A race needs five groups with 32 sounds. They load one at a time while the page of the race is open |
| What happens to the tune? | It plays on. The mix has room for both, and the tune is as loud as it was beside the old engine |

A new menu check compares the sound memory with the disc, and `sounds` films two cars with
different engines. The rev counter follows the engine that one hears, so its needle now
moves at the start line.

The converter has seen made-up recordings in the PC game's own file formats, and some free
ones of real engines, but not yet those of the game.

### The songs

Until now the game had one tune of its own. The menu package now plays the 26
[songs](songs.md) of the PC game. They take turns in the menu and in the races, and each one
shows its name.

| Question | Answer |
| --- | --- |
| Does 97 minutes of music fit? | On the disc, yes: 138 MB in the four bits for each sample that the PC game uses too. In memory a song never is. A ring holds the next 11 seconds of it, and the ARM7 unpacks 86 milliseconds at a time |
| Why pack the songs again? | A frame of the PC game's file needs everything before it. The drive brings the music in pieces, and the ARM7 should begin with any of them. So each sector now starts with the two samples before it. The frames stay where they were, and the noise of the second packing lies 48 to 57 decibels below made-up songs |
| Who has the time to unpack them? | The ARM7 beside the sound chip, between the steps in which it moves the levels of the engine. In a race it still looks at its clock after 100 samples at most, and a step has 88 |
| What if the drive is busy? | It does one thing at a time, and another course takes 0.4 seconds. The music has more than that in memory. The parts of a car wait when a song has less than three seconds left |
| Do races stay the same? | Yes. The new check compares a race with the one of the v19 package, value by value. Its pictures take as long as with Grid Lights: over 330 of them the average differs by 0.02 ms |
| And Grid Lights? | It is a choice on the new page for the sound. While a song plays, the 33 voices of Grid Lights rest. A film with songs has a measured signal from 217 of the board's 255 parts |

A new menu check finds the samples of the disc in the memory of the sound chip, for a song that
went on while another course loaded. The first version let Grid Lights start for one tick
before the first song. Now the choice is made before the other processors get their first
command.

The converter has seen made-up songs in the PC game's own file format, but not yet those of
the game.

### A stick and two triggers

A gamepad was a keyboard with other keys. Board v21 also has a word for the ARM60 with the
position of its stick and triggers, and the [driving model](handling.md#a-stick-and-two-triggers)
takes parts of each input now.

| Question | Answer |
| --- | --- |
| Do keys still drive the same car? | Yes. Old and new model agree in every step of ten drives with 2.4 million random steps, each with another car. A menu check drives a race with keys and with a gamepad that goes all the way, and compares every value |
| How does the answer grow? | Without a jump. For ten cars at 11 speeds and in four bends, one of 256 steps of the stick moves the car by at most 19 cm more in one second. The first version did nothing in the first eighth of the stick at 180 km/h, because angles below one degree counted as straight |
| What was wrong with the brakes? | A light touch replaced the drag of the engine with less than that, so the car rolled farther than without any pedal. The two add up now |
| And with other keys? | Whoever puts the throttle on another key takes the trigger along |

Nobody has driven with a real gamepad yet. The checks replay its positions.

### Every course from the menu

`check_courses.py` raced the courses of the v19 package only. The menu package has more to do
in each frame: rivals with bodies of their own, traffic, recordings, and a song that comes from
the disc. With [`--menu`](menu.md#checks) the test driver now goes through the menu to every
course as well. It has to drive the same race there, and no frame may come late.

On the seven made-up courses each race has the same place, time, hits and points. The slowest
frame of a race takes up to 1.1 ms longer than in the v19 package, and 29.9 ms of 33.3 at most.

### More room in a frame

The ARM60 waits for the ST018, which draws the street and needs the most time in the slowest
frames. A count of every instruction showed where that time goes.

| Question | Answer |
| --- | --- |
| Which part of the street costs the most? | None of them. The clamp that keeps each corner within the limits of the GPU took 3.1 of 14 ms. It ran 1,900 times in a frame, with 17 instructions each time |
| Can it do with less? | With six for most corners. The GPU adds an offset of its own to every corner, so the program sends places without a sign and saves the masks |
| What else was cheap to save? | The strip of shift lights went to the GPU sample by sample, and its dark rim was calculated again in every frame. The words are ready now, and their chips draw while the ST018 is still busy |
| Is it the same picture? | Yes. Recorded drives on four made-up courses show the same 676 pictures as before, dot by dot. For that comparison the wind was off, because its generator runs freely and never repeats |
| How much room is there now? | All seven made-up courses run the same race as before. Their slowest frame took 29.9 of 33.3 ms and takes 27.4 now |

## 2026-12-23 / 0.21.0

### Vinyls for the player's car

The rivals came with their vinyls baked on. The player's car could only change its paint.
Now it wears up to four of the PC game's [vinyls](vinyls.md), and the player picks them and
their colours while the car stands in the showroom.

| Question | Answer |
| --- | --- |
| Can the board draw four layers on a car? | It could, by drawing the car five times. The ARM60 turns every point of it, and there is no time for more. So the menu mixes paint and vinyls into one picture, and the car is drawn once, as before |
| When is there time to mix a picture of 512 KiB? | In the few milliseconds that each frame of the menu waits for the next one. The picture lies in 1,024 tiles, and one tile takes 0.29 ms at most. A change is on the car in less than half a second |
| What does the car show in the meantime? | The picture from before. There are two places for it, and the car changes between two frames |
| Does the disc hold them all? | A car has about 220 vinyls of 512 × 512 texels. Packed to 16 colours in tiles, one takes a quarter of such a texture at most, and much less if it leaves most of the car free |
| Where do the places on the skin come from? | The converter already had them, to bake the paint of the rivals. Each block of the car now stores them beside the ones of its small texture, and the guest exchanges both when the first vinyl comes |
| How does a pearl shine through a picture? | The picture has the colour that one sees from the front, and the light has the rest. The second colour of the pearl is added on top of it |
| Does a race run differently? | No. It takes the same time, and the checks compare it with the v19 package, value by value |

A new check puts four vinyls on the car and compares the picture in the memory of the
PowerVR2 with the converter's model, texel by texel. It found two faults that stopped the
board. A game that started with a saved vinyl wrote the first picture over the car that was
still on display. And the nitrous read the places of its two flames from memory that the
picture now takes.

The save page had 16 free words, and the layers of 24 cars need 100. It has 4 KiB now, and
`scripts/saves.py` carries an older file over.

The converter has seen eight made-up vinyls in the PC game's own file formats, but no real
one yet.

### Decals

The names of tuning makers were only on the rivals. The player's car has them now as well,
on its windows, doors, wings and hood. See [the decals](decals.md).

| Question | Answer |
| --- | --- |
| The PC game draws each decal as a model of its own above the paint. Can the board do that? | Not 24 more of them. But the menu already mixes paint and vinyls into one picture, and the decals on the paint go on top of it. In a race they cost nothing |
| Which texels of that picture lie below a decal? | The converter takes four samples along each side of every texel of the skin, finds their places on the car, and looks for the decal in front of them. Each place of a car becomes a small mask, and every maker is cut to it once |
| And on the glass? | That has no picture, only a colour. The car's body got a thin patch over either window, with a corner of its own texture. In a race that makes 12 triangles more, because the windshield never shows |
| How does the player find an empty place? | It has a yellow frame while the cursor is on it |
| What if the PC game uses one part of the skin for both sides of a car? | Then a decal shows on both, and the name on the far side is mirrored. The converter prints how much of a decal that is |

A new menu check reads a car with eleven decals back from the memory of the PowerVR2. A
second one plays the career, where one event opens the sides of the car and another one the
hood. The first check found two faults, both with a disc that cannot be read: the menu began
the whole picture again for each lost decal, and with two lost ones on the windows it tried
one after the other for ever.

The street program of the ST018 has to fit into 15,360 bytes with all of its variables.
With the vinyls and the sharper buildings it was 96 bytes too large. Two of its tables now
lie [behind the RaceBus](machine.md#playback-and-profiling), which leaves 240 bytes.

The converter has seen made-up decals in the PC game's own file formats, but no real ones
yet.

### A camera for the finish

After a race the car covered the line that leads on to the next page. The PowerVR2 draws
its cars above the whole picture of the PS1 GPU, so letters can never lie on top of one.

| Question | Answer |
| --- | --- |
| Why not move the letters? | The results take the place from the sky down to the car. With the close camera there is even less of it |
| How far back does the camera go? | 9.5 m behind the car and 3.7 m above the road. A roof 1.45 m high then begins below the last line, and a test in `tests/field_lens.c` checks that |
| What does the street need for it? | One more row in `src/view.h`. The street, the shadows and the finish gate already read their camera from there. The road stays drawn down to the lower edge of the screen |
| What about the v19 package? | It keeps its camera. Its results end higher up, and its race must stay the same |

The three result boxes offered the setup page of the v19 package too, which the menu
replaces. The line is gone when the menu is there.

After a won career race the box said "NOT WON" for one picture before "YOU WIN". A race
ends in the middle of a frame, and only the next one settles what it pays. The box waits
for that now.

### Style points and stars

A race paid nothing for a clean lap or a close pass, and all vinyls were free in the
career. Now a race pays [style points](style.md) by the rules of the PC game, and they
unlock the vinyls there. A car gets up to five stars for its looks. They multiply the
points, and some tournaments ask for them.

| Question | Answer |
| --- | --- |
| Where do the rules run? | On the ARM60, behind each step of a race. They see what has happened and change nothing, so the same drive gives the same race with and without them |
| What do they cost? | 0.3 ms in a frame, with the messages on the screen |
| Are they the rules of the PC game? | Those of re-nfsu are there a second time, in Python and floating point. 48 made-up races of 50 seconds go through both, and every kind of news pays the same to within 2 % |
| What had to change? | All cars drive in the player's direction, so a close pass needs half the difference in speed. A car turns 24 degrees from its way at most, so a chained drift counts from two thirds of the angles on |
| Can a career get stuck? | In the PC game it can, when only a tournament is left that asks for stars and there is no money for looks. Here a safety race helps, and no tournament asks for more stars than its player can have, whatever the car |

Three new menu checks play the page: a car with four stars gets four times the points for
the same sprint, a vinyl opens at exactly its points, and a tournament waits for its star.
The film of a career race now shows the page with the points as well.

The converter has seen made-up tables in the PC game's own file formats, but no real ones
yet.

## 2026-12-23 / 0.20.0

### Rivals and traffic in their own cars

Every race had the same three rivals and three civilian cars, in paint that the port had
made up. The menu now brings the cars that the [rivals of the PC game](rivals.md) drive,
and its traffic.

| Question | Answer |
| --- | --- |
| How does any car become 120 triangles? | The first four had measures taken by hand. Now a program looks at the car in 80 slices, each a curve of width over height and of height over width. It finds four corners for every slice that fit it and change little to the next one, and then the seven slices between which straight lines lose least. Made-up cars stay within 3 cm on average |
| And its livery? | Paint, vinyls and stickers lie on the surfaces of the original car. The converter takes four pictures of it, from behind, above, the side and along the rear window, and the few triangles wear those |
| Where do they fit? | On the disc, with 150 KB for each. In memory there are six, where the old six were |
| When is there time to load them? | While the player looks at the page of the race. The street behind the menu is empty, so six cars change in 0.2 seconds without anyone seeing it |
| What if the drawing processor still has the corners of the old car? | It keeps them as long as nothing moves. Every loaded car has a number, and a new one makes it start again |
| Does a race run differently? | No. Driving, crashes and places know nothing of the looks. The menu checks compare each race with the v19 package, value by value |
| What does it cost? | Nothing that shows. The slowest frame of a race stays below 27 ms |

The converter has seen three made-up rivals and a van in the PC game's own file formats,
but no real car yet.

## 2026-12-23 / 0.19.0

### Body parts, rims and a showroom

The player's car was one mesh, seen from behind, with everything that it came with. Now it
is a shell with ten [parts](bodywork.md) that the garage exchanges, and it can be looked at
from all sides.

| Question | Answer |
| --- | --- |
| Can the board load parts one by one? | Yes. Each kind has two places in the memory of the PowerVR2. The next part loads into the one that is not on the screen |
| Who puts a car together? | Nobody has to. Each part has its own list of strips and its own texture, and the depth buffer sorts them. The lists follow one another in one frame |
| What about the gaps between two parts? | Every part loses triangles on its own, so the lines where parts meet would no longer fit. The first part of a kind sets its line, and the ones beside it move their edge there |
| What does a rim cost? | As a model thousands of triangles, as a picture on four rings 592 for the whole car, and 384 in a race |
| Is there time to turn a finer car? | Not at first. The slowest frame of the garage took 31.8 of 33.3 ms |
| Where did the time go? | Each corner of a strip looked up its point, its place and its light. Now the list is sorted the other way: each point knows its corners, and its results go straight to them. The car in the garage went from 18.4 to 14.0 ms, although every multiplication costs as much as a move |
| And the rest? | A new paint, a new tune, its measurement and the workers' batch could fall into one frame. Now each frame of the menu does one of them at most, and the slowest one takes 21.9 ms |
| What became of the gain? | About 15 percent more points and faces for every part, so that bumpers and lamps look rounder. The slowest frame is at 23.4 ms in the garage and 25.7 ms in a race |

These times are from a made-up car in the PC game's own file formats, which went through
the whole converter. The converter has not seen a real car yet.

## 2026-12-22 / 0.18.0

### Paint, windows and light

The player's car had four paints that the port had made up. The PC game has 120, with 18
window tints and 24 neon lights. All of them are now on [one page](looks.md) of the menu.

| Question | Answer |
| --- | --- |
| Where are the colours? | In the list of parts, next to spoilers and rims. A paint names a colour and a material, and the material says how it answers to light |
| Can the guest mix a paint itself? | It has no divider and no floating point, but it needs neither. Each of 16 slopes has seven weights, and a colour takes three multiplications of small numbers. 32 slopes for paint and glass take two frames |
| What does it cost? | Nothing. The four finished tables made up 196 KB of every race program and one is left, so each program is 147 KB smaller |
| Does the usual paint look the same? | Yes, bit for bit. The other three differ by one step of 255 at most |
| How does the light get around the car? | It is painted on the street, below the layer of the car. One large soft light was hidden behind the car. Five small ones along its edges are not |

### Wall pictures loaded on the way

All walls of a course used to share three pages of the PS1's memory. A sprint needs
more than 400 pictures there, and many of them had only 16 × 16 pixels. The pictures of
the whole course now wait in Dreamcast main RAM. The ST018 sends the GPU those that
the car comes close to. [city.md](city.md#pictures-loaded-on-the-way) describes the format.

| Question | Answer |
| --- | --- |
| Who carries the pictures over? | The ST018. It draws the street, so it knows first which sectors come into view, and it can reach both memories |
| Is there time for it? | A picture is sent once, when its sector comes into view. At 96 m/s six cells of 1 KiB in a frame would do, and a frame may send eight |
| What if the car jumps back to the start? | The next four sectors come in the same frame, the rest within the next few. A frame has time for about 80 cells, so the converter leaves those four no more than 72 |
| Where does a picture go? | The converter decides that for every stretch of road, as it knows the whole course. The guest only compares its notes with the plan of the new sector |
| What else did the walls lack? | Colours. Up to 150 pictures had one palette. Now each has its own, with 16 or with 256 colours. Bricks and windows lose nothing visible with 16, and then they can have twice as many pixels |

The converter compares each picture on the wall with the one in the game, pixel by
pixel, and counts a picture more the longer and the larger a driver sees it. On a
scale from 0 to 255 the average difference on all 52 courses fell from 14.2 to 7.7. A
picture has almost four times as many pixels as before.

The test driver raced all 52 courses as in 0.17.0, metre for metre. No frame came
late, and the slowest took 29.8 ms of the 33.3 there are. On the 14 courses that
were measured with both versions, a frame takes the guest 0.2 ms longer on average.
The emulator needed about 2 % more time, measured before the corners below were added.
The street program had 128 of its 15,360 bytes left. Its list of the road ahead has since
moved to the 3DO's memory, which leaves room for 476 more.

| Fault | Cause | Now |
| --- | --- | --- |
| Window bars and rows of bricks on a near wall ran in a zigzag | The GPU draws every panel as two triangles and without perspective | The street program divides a wall that comes close, along it where perspective asks for a corner, and across it where the triangles meet |
| A frame came late when a race started again on a reversed circuit | The compiler had turned the copy of a picture into a loop with one word at a time | The copy moves four words at a time, and the converter knows how much a frame can take |

## 2026-12-22 / 0.17.0

### All drag strips and drift tracks

The port had one of six drag strips and one of eight drift tracks, each for one
car. The menu of board v20 now has all of them for every car: twelve strips,
counting both directions, and eight drift tracks.

A drift track is a loop like a circuit, so little had to change beyond the
other parts of the city and tracks of only 30 sectors. A strip raised more questions.

| Question | Answer |
| --- | --- |
| Where does the course run? | In the middle of the four lanes that its cars start in. The lanes belong to the road network and wander to either side of the route |
| Which lanes are closed? | The converter measures it. It lays every wall of the collision data that stands on the road across the lanes, 2 m by 2 m. The first strip had two closures that somebody had read off the screen |
| What about a wall between two lanes? | It parts them. The guest draws concrete there and refuses a change into it |
| What if the walls leave no way through? | They are coarser than what they stand for. The converter then tries a narrower car. Where a street is closed from side to side, the outer lanes take the streets beside it. A strip that stays blocked is refused |
| What if one lane of the road network ends in another? | The four lanes go on together, by the smallest move that keeps them apart. At first each one picked its next piece by itself, and seven of the twelve strips did not convert |
| How does every car get its shift points? | From its torque curve at each tune level. They are part of the tune, and so is the class that sets how exact a shift has to be |

The rivals used to follow a script made for the first strip. They now drive the
player's own car under the player's rules, look 240 m ahead in their lane and in
the lanes beside it, and let one another in where a lane ends.

The race lab knows drag races too. Each modelled driver reacts and shifts as
late or early as people of its kind do. On the strips of the made-up city:

| Driver | Club wins | Pro wins | Runs that ended in a barrier or a blown engine |
| --- | ---: | ---: | ---: |
| Beginner | 44 % | 5 % | 7 % |
| Average | 74 % | 12 % | 13 % |
| Good | 91 % | 57 % | 14 % |
| Strong | 92 % | 73 % | 12 % |
| Test driver | 100 % | 100 % | 0 % |

The last one is the driver in `src/line.h`. It could not use a gearbox before. The
modelled people only look at the lanes beside their own. It also looks for a way
through one of them into the lane behind it, which the others miss on one of the
twelve strips.

The finish gate, the barriers and the walls are painted by the ARM60 on the
finished street. All three now ask one table, `src/ahead.h`, where the next 16
sectors of the road lie on the screen.

### A garage page with nine parts

The PC game sells nine kinds of parts in three levels each. The port knew only
four tunes, which raise all of them together. Now each part has its own level.

The parts are not independent of each other. The power of an engine depends on
its turbo and its ECU, the push at the wheels on the gearbox, and the grip on
the weight. The guest cannot work this out itself: the ARM60 has no hardware
divider and no floating point. A table with all 262,144 mixes would be far too
big. The nine parts fall into two groups, though, and only the weight belongs to
both. One row for each mix inside a group makes 1,280 rows for a car. A test
compares 304 mixes of each made-up car with the converter, word for word.

The suspension did nothing before. In a corner the load moves to the outer
wheels, and there a tyre gives less grip for each newton. The converter now
compares springs, bars and ride height with those of the stock car and scales
the grip of both axles. The driving model leans the body accordingly. Stock cars
drive as before.

### The career

The PC game's [career](career.md) is a table of events and a set of rules.
`scripts/career.py` puts the table on the disc of board v20. The rules exist
twice, in `src/career.h` for the guest and in Python for the tests. Both play 60
random careers and have to agree after every step.

| Question | Answer |
| --- | --- |
| Where is a tournament while the next course loads? | The table and the event on its way lie outside the memory that the loader replaces. Cash, car and parts are on the save page |
| How does an event change a race? | `src/lineup.h` holds the rivals, their names and skill, the traffic and the time limit. A quick race fills in what it always had. With all modelled drivers, 29 made-up courses end exactly as before |
| How good is a rival of skill 5? | Club and Pro were two sets of constants. A skill lies between them on a straight line, and each step up costs the modelled drivers wins |
| What if a race has fewer than three rivals? | The missing cars count as finished and stand out of sight, so no list of the PowerVR2 runs empty |

Four cases of `check_hub.py` play it on the board: a new career up to its first
race, a win with its purse and the next boot, a blown engine, and the first two
races of a tournament. A test driver also won a whole tournament on three made-up
courses. The purse and the last event of the career followed.

`hub.py` now records two tours of the career for its films. They hold a race that
nobody could write down in advance, because its rivals and its car depend on the
events before it. So the test driver races it in a copy of the package, and the
tour repeats its buttons in the real one.

### Options and a second camera

The PC game lets the player shift, choose a camera and move the keys. The port had
none of it. The menu's page with the keys is now a page of [options](menu.md#options).

| Question | Answer |
| --- | --- |
| Who shifts? | The NES chose the gear, and the engine sound and the shift light follow its choice. With manual gears the player's gear goes to all processors in its place |
| What if two actions want one key? | They swap. While the player tries the keys for one action, each of the others gets its own back |
| Why is the close camera lower too? | At the old height the car would have slid down to the instruments. With both numbers cut by the same ratio its wheels stay on their row |
| What else knew the camera? | The shadows, the headlights on the road, the spray, the tyre marks, the light streaks, the barriers on the strips, the finish gate and the other cars. They now read it from one table, `src/view.h` |

The test driver can use the gear lever too. `hub.py` lets it race with manual gears
and the close camera for a fourth tour, `options`.

The pictures of the far camera are the same as before, apart from single drops of
rain, whose generator runs freely. The street program of the ST018 grew by 152
bytes to 13,972 of 15,360.

### Pictures at their own size

Beside the street, bricks and windows had become blocks of 20 pixels and more.
The converter laid one copy of a picture over one or two sectors of 8 m, however
small it is in the PC game.

| Question | Answer |
| --- | --- |
| How does a wall show a picture several times? | With the [texture window](city.md#pictures-that-repeat) of the PS1 GPU. The first word of a panel is now the command that sets it. In older cities it is only the number of a page, and the street program still reads them |
| Where do 192 KB of pictures for a whole course go? | To what a driver sees most. The converter looks at every panel from seven places along the road and gives each step in size to the picture that gains most |
| Why did many buildings have no lit window? | The PC game adds them to the wall as a second picture. They stood in the street without a wall. Now they are part of its picture |
| What if a picture repeats along a wall close to the camera? | The GPU knows no perspective and bends it. Such a wall has a corner halfway |

Recorded races on twelve courses of the PC game run exactly as before. Their median
frame takes up to 1.1 ms longer and the slowest one 27.2 ms of 33.3, and none is late.
The boards before v19 keep their cities byte for byte.

### Checks

`check_courses.py` is new. It lets the test driver race every course to its finish
line. The builders keep the race programs for it in the folder `drivers`.

`check_hub.py` once reported another approach warning than in the dedicated v19
build. Both runs had stopped 3.3 ms into a frame. The replies of the other processors
had arrived in one of them and not yet in the other. Runs that are compared now end
between two frames.

### Faults that the game's own data showed

| Fault | Cause | Now |
| --- | --- | --- |
| The narrow walls between two shop fronts showed the sign mirrored | Their picture began at the corner, where the one of the street wall begins, and folded back there | It ends at the corner, on both sides of the street |
| A build with `--reuse` and `--chassis` refused its own old package | The class of a car's drag shifts stood in front of the old lines of its header. Such a build compares the beginning | The new line follows the old ones |
| `garage.py --reuse` stopped at an unknown name | The check of an old package lacked an import | The import is there, and a test looks for unknown names in every script |
| The career was not found in the game data | The converter looked in the wrong folder, and not inside the containers of the file | It does both. A test reads a made-up career from files like those of the PC game |
| Five of the six strips had no course map | The PC game draws a map of one strip only | Their route lies on a plain ground |
| One of the eight drift tracks was refused | The middle of a scoring zone lies on the start line | It is the last zone of the lap |
| `replay.py --input` did not know the tour `options` | It had a list of its own | One list, which `tour.py` uses too |
| Nobody got past a slow car on 1214, where only the outer lanes are open for a while and each has walls on both sides | A slow car only needed a lane that stays open | It also needs an open lane beside it where racers catch up with it. On such strips of the race lab most modelled drivers used to crash into it |
| The frame that starts a career event took 33.8 ms | It also set the street behind the menu to its start and worked out the car's figures | The street goes on, and only the pages that show the figures work them out, once for each car. On the made-up game the frame takes 18.0 ms instead of 29.5 |
| The frame that starts a quick race was the slowest of all, 29.0 ms on the made-up game | It also drew the mask of the spray into the picture memory and moved the street behind the menu | The mask is drawn once, when a program begins, and the street stands still in that frame. It takes 22.0 ms, and the slowest frame of all menu checks 25.2 instead of 29.4 |
| The amber letters of the chosen row in the menu had a smeared edge | The sheet of letters has a dark blue edge around each. Amber ink takes the blue out of it, and black shows the picture behind | Dark colors of the sheet have something in each channel. A test puts them under all inks of the guest |

## 2026-12-22 / 0.16.0

### Sprints and reversed tracks

The game has eight sprints and lets every circuit and sprint run in both
directions. Those are 24 courses more than the port had. `scripts/courses.py`
converts them and the menu of board v20 offers them.

Every part of the guest treats a course as a loop: the road samples, the
rivals' view of the bends, the distances between cars, the mirror. A sprint
is not one. There were two ways out.

| Design | Why it was or was not chosen |
| --- | --- |
| A check for the end of the street wherever the course is read | Many places on two processors, one of them the ST018, whose street program has little room left |
| A loop that nobody can close | The street behind the finish leads to the street before the start. The seam lies out of sight of both lines. Only the race length, the split gates and the cars behind the finish know about it |

The second one changed no line of the street renderer. `src/street.h` now
keeps two lengths apart: `LOOP` for places on the course and `LENGTH` for the
race. On a circuit they are equal, so nothing changes there.

A chequered line crosses the road where a lap ends. The PS1 GPU paints it with
the sector samples and the camera of the street renderer, and hides it behind
the crest of a hill or a bend.

`check_hub.py` drives a sprint to its finish line with the test driver's keys.
Holding only the throttle does not get there: the three rivals finish first and
end the race.

With the game's own data the test driver won seven of the new courses from start
to finish without a late frame. The films of these drives showed faults that no
check had seen:

| Fault | Cause | Now |
| --- | --- | --- |
| Shop fronts read backwards | The converter turned the picture on the wrong side of the street. 0.15.0 has this fault too | It turns the picture on the right |
| Signs and billboards seen from behind read backwards | The source draws both sides. The conversion dropped the plate at their back | The plate is kept. A sign without one is turned around |
| Red arrows before right-hand bends pointed left | They were turned around like letters | Only writing is turned |
| A billboard far from the street, shop fronts and buses still read backwards | The converter judged them from 24 m away, when they have left the picture, and knew only the names of signs | It judges from farther away and knows the names of what carries writing |
| The eight circuits kept their mirrored signs, and 1008 a flat backdrop | A build from the 0.7 package took their streets from an old cache | `--scenery` converts them again |
| Concrete slabs hung over the road, and a pillar ended in the air | Upright cards of a viaduct along the street | Only what crosses the whole street is kept, as one beam on two posts |
| The finish line came into view 12 to 23 m before the car | It lies flat on the road | A gate with a chequered board stands over it. It can be made out from about 100 m |
| Barriers began as a blunt grey slab or ended in a spike | They started and stopped at full height | Both ends slope over 8 m |
| The clock and the course's name got lost before the moon, a white wall or the gate | They had no backing | A dark plate lies behind them |
| Distances had leading zeros, a sprint had laps, and the map ran into the length | | As many digits as needed, ONE WAY, and a smaller map |

The barriers' new ends took 164 bytes of the ST018, whose street program now has
13,772 of its 15,360 bytes.

### The release build

Built from the game's own data, the package passes `check_machine.py`, the 13
cases of `check_hub.py`, the three of `check_drag.py` and `check_track.py`. The
drag strip takes 1,685 steps with four Perfect shifts, the barrier ends a drive
after 986 and the blown engine after 369, as in 0.15.0. The roads of the eight
circuits are row for row those of the old cache. Only their scenery is new.

The test driver won eight full races on the new courses and a lap of each circuit.
No frame came late, and a frame has 33.3 ms:

| Circuit | 95 % of the frames, ms | Slowest, ms |
| --- | ---: | ---: |
| 1001 | 25.6 | 26.6 |
| 1002 | 25.5 | 26.7 |
| 1003 | 25.7 | 26.6 |
| 1004 | 25.5 | 26.9 |
| 1005 | 25.6 | 26.8 |
| 1006 | 25.6 | 27.4 |
| 1007 | 25.7 | 26.8 |
| 1008 | 25.5 | 26.9 |

`causal.py` proves all 40 processors on the fixture, and 32 of them on the full
game. Holding back the workers for rivals, pace, lanes, turns and avoidance changes
the race itself, and the check wants the same race with one output missing. The
drive of 15 seconds never gets near a split gate, which three more workers need.

One fault is left on 1003: the narrow walls between two shop fronts still show their
sign mirrored.

### Holding the throttle seldom wins Club

A driver who only held the throttle won 134 of 320 Club races on the eight
circuits, with all 20 cars stock and fully tuned. Without a key the car lines
itself up with the road, and that help also took it off a barrier, so the
barrier did the steering. Now a barrier on the outside of a bend carries the
car until the driver steers off it or it has slowed to 54 km/h. It takes three
quarters of the speed in a second, twice as much as from any other car that
rubs along a rail. Drift events keep the help.

`scripts/race_lab.py` raced its modelled drivers on the PC, before and after:

| 20 cars on 8 circuits | Club wins of 160, stock | Club wins of 160, tuned | Seconds on an empty road, tuned |
| --- | ---: | ---: | ---: |
| Throttle alone | 26, 0 | 108, 16 | 82.1, 101.2 |
| Careful, 8 m/s² | 41, 31 | 50, 45 | 95.3, 95.4 |
| Average, 11 m/s² | 119, 110 | 138, 127 | 86.5, 86.6 |
| Good, 13 m/s² | 133, 129 | 142, 140 | 82.9, 83.1 |
| Strong, 14 m/s² | 141, 143 | 151, 145 | 79.9, 80.2 |
| Test driver | 146, 147 | 151, 151 | 73.8, 73.9 |

A barrier that takes less was tried too. With half and two thirds of this loss
the throttle still won 47 and 41 races in tuned cars, as many as the careful
driver. Club rivals who go faster in a tuned car were worse: they cost the
careful driver 36 of 50 wins. On 1008 the throttle alone still wins in 12 of
the 20 tuned cars.

Five of 1,920 laps used to end at a standstill, because a modelled driver
turned into a barrier and never pressed the throttle again. It now does.

### In-game menu on board v20

The race programs of the garage now contain a [menu](menu.md). On board v20
one boot reaches every track, event, car and tune. Three designs were open.

| Design | Why it was or was not chosen |
| --- | --- |
| A separate menu program | It would need its own renderer, and every race would wait for a load |
| One race program for all courses | Each course is compiled into its program as tables and constants. All code that reads them would have to change |
| The menu inside each race program, and a loader | The menu draws with the race's renderer. A change of car needs no reload |

On the made-up garage a new track takes 0.4 seconds between two pictures. No
frame of the menu or the races came late, and the frame work stayed below
27.5 ms. The same drive gave the same race in the dedicated v19 build, value for
value. That test first failed for three reasons that were not in the game: the
wind generator runs freely from power on, a race that starts without a load
counts frames from the menu, and some counters change while a picture is drawn.

On board v19 the menu sleeps. A 12 second drive with it equals one without it
in every value except addresses and clock readings.

With the real garage of 20 cars and 10 courses all ten checks pass and no frame
is late. The film of its tour showed faults that no check can see:

| Fault | Now |
| --- | --- |
| The car covered part of the records | It leaves the picture on that page |
| A new car's name stood above the old car for 0.4 seconds | The old car leaves at once |
| Start titles and the best score of a drift stood on bright signs and the moon | They have a dark backing, on board v19 too |
| Records and controls named keys that do nothing there | They name only the way back |
| A length of 408 m read 0408 | It has as many digits as it needs |

The TA of the PowerVR2 takes no empty list. A hidden car is therefore drawn far
outside the picture, where all its triangles are flat.

### Exhaust flame and lamps

The recorded drives of 0.15.0 showed a blue cone hanging from the exhaust and
dark discs around the tail lamps. Both had the same cause. The 0.15.0 sprites
faded to black at the edge, for a chip that can add light. VDP1 can only
replace a pixel or average it with the picture, so a black edge darkened the
paint and the road.

Every pixel of these sprites is now bright, and the edge thins out in a 4 by 4
dot pattern. At full strength the flame is a jet of 31 to 38 pixels instead of
a cone of 48 to 55. The PS1 GPU, which can add light, puts a blue patch on the
road below it and a longer one in the wet surface. The private build draws this
art itself instead of copying it from the 0.7 conversion.

On the made-up street the drive ends in the same place as before. The 95th
percentile of the frame work rose from 21,435 to 21,551 µs.

## 2026-12-22 / 0.15.0

This version joins two pieces of work: a driving model with tyres, below, and
the street depth in the next section, with some faults of that street fixed.

### Handling

`src/driving.h` now moves two axles with a tyre limit, a heading and a yaw
rate. [Handling](handling.md) describes the model, the measurements against
0.14.0 and the limits.

In 0.14.0 a key set the speed across the road, so the car cornered at 22 to
121 m/s² and never ran out of grip. The brake set the slip angle, 14 degrees
within 0.2 seconds, and it ended just as fast. A rail stopped the sideways
speed but could not turn the car. `scripts/handling_trace.py` records both
models under the same keys.

| Expectation | 0.14.0 | 0.15.0 | Cause |
| --- | --- | --- | --- |
| Slide reference | 14 degrees after 12 steps, gone after 8 more | 8.2 degrees after 27 steps on a bend, 12.7 at most, caught in 0.15 s | The rear axle has to lose its grip first |
| Cornering | No limit | 14 to 15 m/s² | Tyres |
| Leaning on a rail with the throttle held | Hardly any loss, except against Pro rivals | Over a third of the speed in a second | It was the fastest way round a circuit |
| Pro rivals | 20 m/s² in bends, extra pull and target speed | Two thirds of the player's grip and the player's pull | The old field left every tyre behind |
| Club rivals | 9 m/s² in bends | 6.75 m/s² | A careful driver should stay with them |
| Nitrous that wins Pro in `tests/pack.c` | 540 steps | 60 steps | Rivals pull like the player's car |
| Drift Attack medals | Gold at 3,000 points | 3,000, 8,000 and 16,000 | Slides last longer, so nearly every drive earned gold |
| Tune image | 80 words | 92 words | Twelve chassis constants follow the tables |
| Test driver in `src/line.h` | Steers at once towards its line | Judges where the car will be in 0.8 s and brakes for bends | The car has inertia |
| `drift.json` and `drift-track.json` | A fixed list of presses | The test driver's own drive, recorded by each build | A fixed list misses the bends after a handling change |

`scripts/race_lab.py` races made-up drivers on the host with the guest's own
driving, rival and contact code. The drivers press keys like a person. They
see the road 200 ms late, the strong one 150 ms, and brake for the cornering
speed they trust. One lap on twelve made-up roads:

| 12 races | Club wins | Mean place | Pro wins | Mean place | Seconds behind the first Pro rival | Seconds on an empty road |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Throttle alone | 0 | 3.9 | 0 | 4.0 | 31.8 | 102.4 |
| Careful, 8 m/s² | 8 | 1.6 | 0 | 3.9 | 9.4 | 102.7 |
| Average, 11 m/s² | 12 | 1.0 | 4 | 2.4 | 2.0 | 93.0 |
| Good, 13 m/s² | 12 | 1.0 | 9 | 1.3 | -0.3 | 88.5 |
| Strong, 14 m/s² | 11 | 1.2 | 11 | 1.1 | -0.6 | 84.8 |
| Test driver | 11 | 1.2 | 11 | 1.2 | -0.1 | 82.4 |

In the same kind of test the Pro field of 0.14.0 finished 18 to 34 seconds
ahead of the four drivers.

The eight circuits of the game are harder than these roads. Four settings of
the rivals ran there with the stock RX7, and with five cars as delivered and
fully tuned:

| Pro / Club cornering | Strong wins Pro, RX7 | Strong wins Pro, 80 races | Careful in Club, mean place | Average wins Club |
| --- | ---: | ---: | ---: | ---: |
| 13.1 / 9 m/s² | 0 of 8 | 2 | 3.5 | 4 of 8 |
| 12.0 / 8.25 m/s² | 1 of 8 | 9 | 3.1 | 6 of 8 |
| 11.1 / 7.5 m/s² | 3 of 8 | 12 | 3.3 | 6 of 8 |
| 10.2 / 6.75 m/s² | 5 of 8 | 18 | 2.1 | 6 of 8 |

The last row became the default. Holding the throttle without steering still
wins Club in 3 of the 8 races with the RX7 and in 36 of the 80. Club rivals
never plan for more than 41 m/s, and the player's car is faster on a straight.
Their top speed should follow the player's class next.

The same tool scores a minute of Drift Attack in traffic, on twelve
made-up city roads:

| 12 runs | Lowest | Median | Highest | Gold, silver, bronze |
| --- | ---: | ---: | ---: | ---: |
| Beginner | 696 | 4,764 | 10,957 | 0, 1, 6 |
| Average | 939 | 10,147 | 22,467 | 1, 5, 5 |
| Strong | 1,732 | 12,723 | 21,922 | 3, 7, 1 |
| Test driver | 10,463 | 19,888 | 31,443 | 8, 4, 0 |

The cars of the game corner at 13 to 18 m/s² from stock to fully tuned and
stop from 100 km/h in 21 to 33 m.

A physics step takes 189 µs on the ARM60, against 82 µs, so a frame of two
steps costs 0.2 ms more. In 45 s of Market Street the frame work took 21.1 ms
in the median, 25.7 ms at the 95th percentile and 26.6 ms at worst. No frame
was late. The Drag results did not change.

### Street

The first 24 s of all eight circuits, the drag strip and the drift course,
filmed on the real board, showed these faults. Each now has a check in
`tests/test_street.py`.

| Fault | Cause | Now |
| --- | --- | --- |
| A black strip beside the pavement in the bottom corners | The packet clamp moved one corner of the ground by itself | The guest cuts the ground at the edge of the picture |
| Barriers vanished beside the car | The sector behind the lens had the wrong number | It uses its own |
| Rails stopped at full height, or came and went | The view angle decided where they stood | The course decides, and a rail slopes to the pavement over 8 m at its ends |
| Light of far shops hung in front of the rail | It followed the shop | It lies on the wet road |
| Warm lamps cast a blue streak and no pool | They carried the mark of a shop sign | Every lamp lights the road in its own colour |

The black strip shrank from 937 to 16 pixels per frame on the drag strip and
from 218 to 13 on 1002. All ten courses kept their distance and hits, with
no late frame. Frame work p95 stayed within 0.1 ms, at 25.4 ms or less. The
slowest frame was 28.3 ms, on 1008, where it was 27.3 ms before.

The fixes need about 400 bytes more in the ST018. Its program may now grow to
15,360 bytes instead of 14,336. The stack above it holds at most 512 bytes by
the compiler's count, and 488 were touched in 40 s of driving. That leaves
1,008.

Still open: the ground beyond the pavement ends after 40 m and turns black.
Drawing it to 64 m removed only about 5% of the black pixels on four circuits
and made the slowest frames slower, so it was dropped. The top edge of a
barrier close to the camera can stop short of the bottom of the picture.

### The finished build

The build with the game data passed every check on the v19 board.

| Check | Result |
| --- | --- |
| Full Club race on Market Street, test driver | 1st in 114.6 s with 6 hits |
| Full Pro race, test driver | 1st in 113.2 s with 3 hits |
| Full Pro race, throttle alone | 4th in 125.6 s |
| Drag, win / blown engine / barrier | 1,685 / 369 / 986 steps, as before |
| Drift Track 2, test driver | 1,373 points |
| Drift Attack, test driver | 14,903 points, silver |
| First picture change after a steering key | 50.5 ms on average, 61.7 ms at worst |
| Frame work on the eight circuits, p95 | 25.4 to 26.0 ms, 27.2 ms at worst, no late frame |
| Host speed without / with the dashboard | 41.5 / 38.5 frames per second |
| ST018 street program with its data | 14,320 of 15,360 bytes |

Sixteen frames of each of the two recorded drives showed what to fix next:

- The nitrous flame hangs straight down from the exhaust like a cone.
- A barrier on the left still ends in a blunt vertical face.
- Zebra crossings are flat grey and reflect nothing.
- The test driver lost a chain of 7,571 drift points in traffic, although it
  should bank from 6,000.

## 2026-12-21 / World depth

Sixteen views of 0.14.0 on 1001, the drag strip and the drift course showed
these faults, worst first.

1. Lane dashes bent into zigzags beyond about 10 m.
2. Nothing solid stood at the kerb. The invisible wall had no cause.
3. Black gaps opened between the pavement and the skyline.
4. Building fronts had one flat tint from base to roof.
5. Lamps lit the wet road but not the pavement or the walls near them.
6. Few objects passed close to the car, so speed was hard to read.

| 0.14.0 budget, 45 s of 1001 | Used | Limit |
| --- | ---: | ---: |
| ARM60 frame work, median / p95 / worst | 20.2 / 24.9 / 26.3 ms | 30 ms |
| of which simulation, on a worker frame | 5.1 ms | |
| of which waiting for the ST018 and fleet lists | 17.3 ms | |
| PS1 triangles / rectangles / pixels per frame | 756 / 169 / 758 k | |
| PS1 GP0 words per frame, ST018 / ARM60 | 2,934 / 1,316 | |
| Saturn VDP1 commands / pixels per frame | 3.1 / 792 | |
| PVR2 lists / triangles / DMA words per frame | 4.5 / 1,322 / 31,772 | |
| ST018 program and data | 13,952 bytes | 14,336 |
| PS1 VRAM right of the display | all six pages | 1 MiB |

The PS1 backend has no Gouraud shading, so a gradient needs a second pass.

### Roadside

The ARM60 now draws the player shadow, headlight beams, tail reflections,
wake and rain after the ST018 finishes. With the same drive, 385 of 450
frames matched pixel for pixel. The rest differ by a few dozen rain pixels,
because the 6507 that steers the rain runs freely. The move freed 1,272
bytes and a shared coordinate clamp freed more. The roadside uses part of
that and leaves 1,160.

Runs of concrete barrier follow the kerb. Marker posts and cabinets fill
other sectors, and a dark paved strip closes the gap beside the nearest
40 m of road. An earlier version placed barriers from the sector start and
put one on the asphalt where 1001 narrows. It also ran the ground to the
horizon and hid the lit skyline. Both faults are now tests.

| Eight-second drive, 1001 | 0.14.0 | Roadside |
| --- | ---: | ---: |
| Frame work p95 | 24.77 ms | 24.94 ms |
| Frame work median | 13.61 ms | 17.29 ms |
| Guest frames per second / late | 30.0001 / 0 | 30.0000 / 0 |
| Host frames per second with collection | 42.1 | 39.7 |

### Light on the street

Each lamp now lays a pool on the road, kerb and pavement. A near wall is
drawn as four storeys of its own texture, brightest at the pavement. Bays
beside a lamp are brighter and warmer, and upper tiers stay dark. A first try
added the halo texture to the walls. Its light fell off too fast to read, and
few walls had a lamp, so it was dropped.

The ST018 has 336 bytes left. The PS1 draws 1,053 triangles per frame over
45 s. The finished private package against 0.14.0, eight seconds of 1001:

| | 0.14.0 | World depth |
| --- | ---: | ---: |
| Frame work, median / p95 | 15.53 / 25.08 ms | 19.02 / 25.37 ms |
| Guest frames per second / late | 30.0001 / 0 | 30.0000 / 0 |
| Host frames per second with collection | 42.0 | 38.8 |

The drag, drift and brake-slide checks gave the 0.14.0 results. In 599
matching film frames, pixels that changed for one frame and came back
averaged 556, against 574 in 0.14.0. A 40 s film had no late frames.
Not tested: a live window, a controller, live audio or the other circuits.

Still open: a black strip shows at the bottom corner of a wide pavement, as
before. The building textures are coarse up close, the pieces of wall at
narrowings end abruptly, and reflections ignore what stands in front of them.
There are no parked cars. PS1 VRAM is full, so finer walls need a new atlas.

## 2026-12-21 / Checks for the current field

Four checks failed on 0.13.0 and 0.14.0. The game had moved on and the
expectations had not. The packaged game is unchanged.

| Check | Why it failed | What it expects now |
| --- | --- | --- |
| `test_ta_drive.py` | Stopped 28.3 ms into frame 129. V19 publishes at 30 ms | Stops at 4,398 ms, after that frame and before the next |
| `causal.py` | Stopped 20 or 30 ms into the last frame | Settles for 232 ms on v19 and v20 |
| `qualify.py --race` | The idle run overflowed the 524,288-row trace. The fixture demanded a rail contact that no longer happens | The idle run alone may drop trace rows, since it reads only the final state. The private course still demands a contact on throttle. The fixture demands none |
| `qualify.py --duel` | Expected throttle alone to beat the Pro field | A driven run must win Pro, and throttle alone must lose after both splits |

The driven run comes from `scripts/line.py`. It rebuilds the race program
from the package's own headers, requires it to match the package byte for
byte, then builds it again with the test driver in `src/line.h`. The driver
presses the digital buttons once per frame. Those presses replay on the
untouched package, which must win with the same time, distance and hits.
A fixed list of presses would go stale with every handling change. If this
driver stops winning, look at the handling before touching the check.

| 0.14.0, RX7, 1001 | Place | Time |
| --- | ---: | ---: |
| Club, throttle alone | 1 | 81.32 s |
| Club, no input | 4 | Field finishes at 130.02 s |
| Pro, driven | 1 | 83.70 s |
| Pro, throttle alone | 4 | Field finishes at 91.55 s |

Each check was also run against a wrong build. A held throttle fails the race
and the duel. A build that ignores the wheel fails `test_ta_drive.py`.
`causal.py` rejects an unchanged processor, another processor's result and the
old stop time. `tests/test_qualify.py` covers the result rules without data.

The processor check passed on the v19 fixture for 15.232 guest seconds. All
40 entries ran, and holding each one's result changed the picture, sound or
motion it feeds. 39 run firmware and the PS1 GTE runs commands. The private
data build was not used for that check.

## 2026-12-22 / BootHush main

The v19 board now builds from one BootHush checkout that also carries the
cartridge, project and Desktop SDK. BootHush keeps two boards named v18. The
raster board that v19 extends lives in `boards/raster-v18`, so the machine
files and `nsfu_machine.board_dir` look there first. The SDK loads as a
package, because `scripts/cartridge.py` hid its module of the same name.

On Linux with synthetic inputs, a 12 second drive ended at 63,780,475 ticks
on both the 0.13.0 engine revision and the merged one. Reports, trace, video
frames and audio matched byte for byte. The Windows binary hashes in
`project.lock.json` still describe the 0.13.0 engine. A Windows build and a
run with the owner's data are still needed before the next release.

## 2026-12-21 / 0.14.0

The race reads the controls on every 30 Hz frame and takes two 60 Hz steps
before drawing it. Version 0.13.0 read them on every second frame, took four
steps and drew a halfway pose in between. The worker batch, rival plans,
nitrous charge, music pulse and history graphs still run on every second
live frame. The engine pin and executables are unchanged from 0.13.0.

### Input measurements

`scripts/check_input.py` replays a 45 ms tap that falls wholly between two
of the old reads, at four phases. It also taps pause, a Drag lane and a Drag
shift, and times the first changed picture for a held wheel at six phases.

| Private package, headless guest time | 0.13.0 | 0.14.0 |
| --- | ---: | ---: |
| Steering taps acted on | 0 of 4 | 4 of 4 |
| Pause, lane and shift taps | none | each once |
| Held lane control / held shift, actions | 3 / 1 | 3 / 1 |
| Mean time to a changed picture | 67.2 ms | 50.5 ms |
| Worst time to a changed picture | 94.7 ms | 61.7 ms |

These are guest times for scheduled switches. They exclude the controller,
host queue and monitor.

### Changed reference results

The replay files keep their timestamps. Each edge comes 22 ms after one of
the old reads, so the car now responds one frame, or two steps, sooner.
Delaying the same edges by one frame restored the 0.13.0 position, speed,
clock and score at each aligned sample of Market Street, 1302 and 1201,
including 1,681 steps with five Perfect upshifts and 1,176 drift points.
A restart also begins on the next frame rather than the next even one. With
that frame allowed for, Drift Attack and Knockout matched as well. The rain
direction varies because its 6507 runs freely between requests. Draw
counters and peak body angles vary because halfway poses are gone.

| Check | 0.13.0 | 0.14.0 | Cause |
| --- | ---: | ---: | --- |
| 1201 finish | 1,681 steps | 1,685 steps | Shift into third comes two steps before its Perfect band, grades Good and earns less thrust |
| 1201 Perfect upshifts, with launch | 5 | 4 | Same shift |
| 1201 without lane changes | step 984 | step 986 | Same shift |
| 1201 held in first | step 369 | step 369 | No edges after the start |
| 1302 score | 1,176 | 1,168 | Slides start and end two steps sooner |
| Proximity sample | 6.659 s | 6.592 s | Earlier braking slows the approach. The old sample time falls outside the red warning |

### Verification

- Two eight-second Market Street runs with collection on and two with it off
  agreed on state, PCM, ticks and 237 frames. The guest presented 30.0001
  frames per second with zero late frames, a 33.371 ms longest interval and
  25.076 ms p95 work. The 0.13.0 package measured 26.118 ms p95 work.
- Headless host throughput was 43.0 frames per second with collection and
  45.8 without. The 0.13.0 package reached 41.8 with collection.
- A 20-second film held 30.0000 frames per second with zero late frames and
  activity on all 254 entries.
- Launchers, machine checks, the three Drag cases, Drift Track 2, the brake
  slide, pause, recovery, reverse and restart checks passed. So did the unit
  modules, apart from the tile accelerator count below.
- Four existing checks failed identically on 0.13.0 source. They are corrected
  in the section above.
- Not tested: a live window, a physical controller, live audio.

The controls were then joined with the BootHush main and v20 menu work. On
Linux with the synthetic course, the joined source compiles to the same v19
race program, byte for byte, as the source measured above. The v20 menu
build passed the same tap check with the same picture times. The unit suite
passed there. Its 18 skipped tests need the owner's data or a Windows
package.

## 2026-12-21 / 0.13.0

Open **Drag-NSFU-BH.cmd** in the new native Windows package. The [Drag
guide](drag.md) covers controls, PC data conversion and fixed-point changes.
The source pin is unchanged. The local BootHush v19 dependency remains
`9a9e5f70499e228ff438e6c9b896f7dcd221ed47` per project.lock.json.
The packaged CLI matched SHA-256
`3d563716b4728b5de4eb66e1778edf5d5095db80a6f8c0b76d0b10cafa3c2858`.
The build used the existing Windows runtime and LLVM-MinGW. No emulator
or Tideworks edits. The 0.12.0 folder and its saves remain separate.

### Play and verification

- Converted the forward 1201 course from the owner's data. The timed mile
  uses 201 sectors, 1,814 scenery panels and two closure intervals from
  track collisions. The stock RX7 competes with three rivals. The player
  controls the transmission after launch. The two presets keep separate
  records in the reserved tail of the existing save.
- First place in 1,681 active steps (28.017 s). The board graded the launch
  and four upshifts Perfect, cleared both closures in two lane changes,
  reached 265 km/h and recorded no contacts or missed deadlines. A new
  boot with the same disposable battery reloaded the time. Holding first
  gear retired the car at step 369. Removing only lateral input totalled
  it at step 984. Both failures left the record empty after reboot.
- In two eight-second runs, the monitor collection switch preserved ticks,
  race state, event words, mixed PCM and the frame count. With collection
  active the guest presented 237 frames after startup at 30.00004 Hz,
  with zero late frames, 33.366 ms p95 interval and 23.559 ms p95 work.
  Wall time was 5.96 s or 39.75 frames per second headlessly. See the
  [CPU and graphics counts](processors.md). These samples do not measure
  physical controls, live window pacing or sustained laptop thermals.
- The project check, training fixture and private machine checks passed.
  The SDK validated and booted the separate private stock 1001 cartridge
  for 450 ms, ten frames and 19,849 samples. Drag needs the native folder.
  The garage generated 640 profiles across 275 unique images. The Play
  launcher, renamed shortcut with stale neighbours, event launchers and
  a garage selection booted from outside the package. The 1302 regression
  banked and reloaded 1,176 points. Windows headless only. Of 96 targeted
  regression cases, 89 passed and seven skipped. The Drag and nitrous
  checks ran, including synthetic races on both difficulty presets.
- The strip uses four continuous lanes and three civilian slots. Scenery
  remains panel-based. The PC career, full vehicle dynamics and world
  geometry are still incomplete. The street processor has 384 bytes left
  in its program allocation. The ARM60 issues the new PS1 draw calls.

Run these checks from the project source with the private package in place.
The race checks use a temporary battery outside the package.

~~~powershell
$builds = '..\Builds\org.segaboy.nsfu-bh'
$pkg = "$builds\NSFU-BH-0.13.0"
python -B scripts/check_drag.py $pkg
python -B scripts/check_drag.py $pkg --case barrier
python -B scripts/check_drag.py $pkg --case heat
~~~

## 2026-12-20 / 0.12.0

The native Windows x64 build adds Drift Track 2 and Lap Knockout after
the 0.11.0 Drift Attack prototype. [Event rules and controls](events.md)
describe the source pin, approximations, launcher differences and save
layout. The guest reuses the existing v19 machine, CLI and board DLL
pinned in [project.lock.json](../project.lock.json). The isolated engine
remains at `9a9e5f70499e228ff438e6c9b896f7dcd221ed47`. The project check
and cartridge adapter use the separate BootHush checkout at
`0db87e27d22bd08e5fbec53b0c2e938f9b2da10c`. No emulator or Tideworks
source changes were needed. The v19 engine remains local-only.

### Course and presentation

- Drift Track 2 uses the owner's PC route 1302, RB scenery, drift asphalt
  and four zone awards. The 51 guest sectors span 408 m. The score test
  finished in 898 active steps, with 1,176 points and a best slide of 248.
  Focus scored 574, Eclipse 527, Civic 498. A second boot reloaded the
  best with a fresh live score. The test used a disposable battery.
- A 20 s recording measured 597 guest publications after startup, 30.00002
  frames/s, no late frames and 33.362 ms p95 intervals. Guest work measured
  18.634 ms median and 23.232 ms p95. The monitor showed 40 active processor
  entries and 31 off-page at 11.197 s. The full census counted 254 IDs with
  signals, including 39 instruction streams, GTE, 94 memory entries and 36
  non-silent stems. Signals alone do not prove each device is essential.
- The capture includes 600 encoded 1920 by 1080 frames and AAC audio.
  The 640 by 480 game fills 1440 by 1080, next to the 480-pixel dashboard.
  Collecting every image, monitor and audio block to disk took 29.15 s
  before encoding. Capture throughput and guest cadence measure different
  things. Windowed frame pacing and live controls remain unmeasured.
- The ST018 places each rear lamp reflection using the projected bumper,
  angle and depth. PS1 draws the tapered wet streaks, tyre spray and the
  short history of rear tyre contacts. The renderer uses textured blended
  primitives supported by the pinned board. The track mirror drops centre
  stripes and the circuit adds continuous guardrails on the drift course.

### Validation and limits

The v19 training fixture and the private package passed machine-versus-lock
checks. The SDK reopened the private stock cartridge, validated the design,
and published ten frames and 19,849 samples in 450 ms. The direct, renamed,
garage and event launchers passed from a separate folder, including stale
neighbours. The garage audit covered 640 profiles and 275 unique images.
Boot samples covered all 20 cars, eight circuits and four tune levels.
The base uses a trusted 0.7.0 conversion. Track 1008 retains its combined
panorama. Track 1302 is a separate stock RX7 profile with original artwork
converted from local data.

The Knockout harness tested the source crossing order and three-lap win
and loss cases on a synthetic course. The headless road replay checked
the four-starter menu and grid. The Drift Attack prototype banked a 1,167
point chain, dropped 663 on a wall and 82 on recovery. The scoring harness
covers the 60-second boundary. Windows was tested headlessly. Physical
controls, Linux and the complete PC campaign remain open.

Run the following from the game source with a fresh private output folder.

~~~powershell
$builds = '..\Builds\org.segaboy.nsfu-bh'
$pkg = "$builds\NSFU-BH-0.12.0"
python -B scripts/check_track.py $pkg
python -B scripts/replay.py $pkg "$builds\drift-012-repeat" --input drift-track --film --fps 30 --seconds 20
python -B scripts/participation.py $pkg "$builds\drift-012-repeat"
~~~

## 2026-12-15 / 0.10.0

The isolated BootHush branch `ports/nsfu-machine` contains dispatch and rendering
changes in `0ad102a` and [v19](board-v19.md) in `9a9e5f70499e228ff438e6c9b896f7dcd221ed47`.
The Windows x64 build uses the updated resolver, machine and runtime objects
with the existing local host libraries. CLI SHA-256 `3d563716b4728b5de4eb66e1778edf5d5095db80a6f8c0b76d0b10cafa3c2858`.
Board DLL SHA-256 `08828477eda9bf48ccccd9b3147cd80d2f71da9ad008501c7a8f4155a2daae52`. The package ships the CLI.

### Performance

Three alternating 5.2 s runs used identical drive inputs with audio streaming
and activity counters enabled. The CLI ran unthrottled. Each run includes
startup. State, sample hashes and tick counts matched within each release.
The comparison keeps the same car, track and controls. Guest logic and
scheduler changes are measured together.

| Measurement | 0.9.0 | 0.10.0 |
| --- | ---: | ---: |
| Published frames | 153 | 153 |
| Median elapsed seconds | 5.616 | 3.049 |
| Median host throughput, frames/s | 27.25 | 50.18 |
| Median real-time multiple | 0.926 | 1.705 |
| Scheduler steps | 50,844,649 | 32,710,690 |
| Guest work, median / p95 in ms | 12.062 / 23.146 | 12.668 / 24.786 |
| Late frames | 0 | 0 |

Disabling monitor collection gave 51.60 frames/s in 0.10.0. The median
collection cost was 2.8% in wall time. This test excludes window painting.
The speedup comes from fewer repeated worker polls, more efficient time
ordering, ARM register iteration and faster graphics paths. The new
instrumentation adds a little guest work.

The 20.2 s drive produced 603 frames in 13.049 wall seconds, 46.21
frames/s of host throughput. Guest timestamps measured 29.99998 frames/s
with 33.333 ms median, 33.361 ms p95 and 33.374 ms maximum intervals.
Median guest work was 18.612 ms, p95 was 26.089 ms and no frame ran late.
The activity report counted 8,181,144 distinct bytes populated in guest
banks. This excludes host process memory. The headless mixer generated
890,828 samples without rejected samples or output failures. Hardware audio
underruns, live window refresh, physical controls and Linux remain untested.

### Device evidence and packaging

- A 10 s dashboard recording reached 172 km/h. It showed activity on all 254 entries. The [processor notes](processors.md) distinguish processor, device and bank evidence from independent causal tests.
- The 21 history channels each received 149 writes and 298 reads. Both lighting bridges reported 297 reads and writes on their device ends and 150 in each direction on the Genesis. TMU0 returned 150 samples. The selector switched 450 times.
- All 36 audio stems produced nonzero samples. YM2610 and T6W28 supplied 46,736 and 47,042 respectively. The mono mix had zero clipped samples.
- The recording includes the initial warm-up and 297 game publications in 300 video frames. Exporting raw frames and monitoring at 30 Hz took 10.58 wall seconds before encoding. The panel took 1.286 s across 300 draws. Both H.264 files have 300 frames at 1920 by 1080 and 30 fps with identical AAC. Sizes were 36,941,662 and 19,800,000 bytes.
- The installed machine and frozen lock returned matching state, RGB and PCM hashes. Both launchers and the renamed shortcut passed from a separate directory with stale neighbors. All 640 garage choices and 275 unique objects passed the audit. A boot sample covered all 20 cars, 8 circuits and 4 tune levels. Mirror swaps passed on the alternate course. Course 1008 retains its older combined panorama.
- The game suite passed 149 tests and skipped 17 optional cases. A separate private garage run passed the previously skipped profile test. BootHush passed 26 machine tests including C API parity, six v18 and six v19 integration tests. The embedded synthetic driving and rejection tests passed. Standalone ARM, scheduler, graphics, PVR tile and TA regressions passed.
- All six isolated Tideworks Vault reports matched their previous bytes. The full Tideworks campaign was not rerun. Both shared working trees stayed clean.

To repeat the comparison from the game repository with fresh output paths, run

~~~powershell
$local = '..\.nsfu-bh-local'
$pkg = "$local\NSFU-BH-0.10.0"
python -B scripts/replay.py $pkg "$local\comparison-010-repeat" --seconds 5.2 --benchmark 3 --baseline "$local\NSFU-BH-0.9.0"
python -B scripts/replay.py $pkg "$local\drive-010-repeat" --seconds 10 --fps 30 --film
python -B scripts/participation.py $pkg "$local\drive-010-repeat"
~~~

## 2026-12-15 / 0.9.0

BootHush `a81e4d4582626fc5b2cb668f5cafd4fb6ad60b80` adds [v18](board-v18.md) on a local branch. The isolated Windows CLI was linked from the updated resolver, machine and runtime objects plus the matching existing host objects and libraries. CLI SHA-256 `5b4a0745b9d0742ac8055a8882a4ebb540de4a34d4981cab94f3c2e0c65f4e61`. The new C library SHA-256 is `bf85a47cfe568b026fe7c5968c7b6530a1e532e26aa61395340f049a4d0b515c`.

| Check | Observed |
| --- | --- |
| Strict validation | 254 registered entries, 32 display functions, 40 processor interfaces, zero missing backends |
| Device tests | All 25 per-device C++ vectors, both ARM masters, rejected invalid accesses, custom subset and wiring tests passed |
| Guest dashboard run | 4.15 s guest time, 121 publications, zero late, 11.885 ms median and 20.292 ms p95 guest work |
| Host speed in that run | 19.57 fps with sampled graphics, audio and dashboard evidence. Interactive speed remains unmeasured |
| Activity | 203 of 254 observed including all 39 firmware engines, GTE, 25 new devices, 61 banks. 51 entries lack evidence in this run |
| New devices | 35 commands per device, 280 result words read from each, 1,120 DMA bytes on the SCU |
| In-process host | Right turn, 4.5 s, 55 km/h, 132 frames, 198,450 samples, no trace drops or late frames |
| Windows package | Stock RX7 and Skyline / 1008 / tune 3 launched headlessly. All 640 choices and 270 unique objects audited. Player saves are separate |
| Regression tests | 146 passed, 17 optional cases skipped in the game suite. 26 BootHush machine tests and six new raster integration tests passed |

The game uses the previously converted private garage. Track 1008 retains the older combined panorama. Automatic review interrupted the isolated Tideworks comparison after flagging an outbound Visual Studio telemetry connection. All six Vault reports matched byte for byte. The 144 captured campaign frames matched the archived baseline. The remaining 40 samples, campaign audio, final manifest and dashboard-off comparison are unverified. Neither a physical controller nor the live player window was tested. Linux remains untested.

## 2026-12-15 / 0.8.1

The [SDK port](machine.md) uses BootHush main at `85d4fb19daec3a563374f2035815dc0c0e6ef8f9`. The source checkout and staged Windows x64 developer kit matched on the SDK, public C header, all-chips selector and frozen v17 lock. The staged CLI SHA-256 is `bd8ec9ee0ff5926a8c3b5d378ed51babbe488c7edf44514696ebde90dad1900a`. The board DLL SHA-256 is `2f07dfb5836300e02d348fbef322294e294f1a111683fd560e123317c8a74945`. No emulator or Tideworks source changes were required.

The migration preserved the guest ABI and the 0.8.0 guest images, including the 1008 art fallback. It audited all 640 combinations and 270 unique objects before and after the move. Play, the moved Start shortcut beside stale launchers and Garage with Skyline / 1008 / tune 3 each booted with `--check`. The automatic regression run passed 146 Python tests with 17 optional private cases skipped. The embedded CTest suite passed both its control and error cases.

| Comparison | Result |
| --- | --- |
| SDK machine vs frozen lock vs previous Windows runtime, 450 ms | Identical 164-word guest state, final 640 by 480 RGB frame, 11 publications and all 19,845 PCM samples |
| New C host, 0.8.1 machine vs 0.8.0 lock, right at 3.7 s | At 4.5 s the same 43,404,668 ticks, 132 publications, video and audio fingerprints, 198,450 samples, 55 km/h and lateral position 1099/256 m |
| SDK dashboard replay, 4.15 s | 121 frames, zero late guest frames, 39 instruction streams, 61 GTE commands and 61 reads, 159,210 PVR2 triangles |
| Full inventory in that replay | 165 of 254 entries observed, 64 with no qualifying observation, 25 without backends |

Measured guest work was 10.964 ms median and 19.582 ms p95. The headless run with evidence and dashboard capture took 6.168 wall seconds, or 19.6 published frames per host second. This includes startup and capture overhead. Window pacing, live audio, controller hardware, Linux execution and a complete race were outside this check. No new per-chip causal claim follows from the short activity audit.

## 2026-12-15 / 0.8.0

[Play](../README.md) starts the stock RX7 at Market Street. [City blocks](city.md) now have depth, roof edges and inset glass with luminous trim. The PS1 draws wider sidewalks, raised curbs, rails, crossing stripes and wet highlights. A separately scrolled 1024 by 256 Saturn VDP2 direct-color layer shows the distant towers behind that scene. PowerVR2 handles the seven vehicle meshes, depth and final 640 by 480 output. The 32X mirror and radar track all six nearby cars. The player and field share one focal length. Contact wraps around the lap boundary, while ranking uses unwrapped distance. The [RSP and TOM](road-jobs.md) evaluate two road samples for headlight intensity and visibility.

BootHush at e1852c05a7005cc65f53e0395d4834e653de568a adds the v17 lock ccd62e0b46571c147eb3a003a2752845d5a98f9e26393ccba72623d0a9082c54. The packaged standard build SHA-256 is da38798b6e3cf1180ee32510b913773c35854d3419172625186151b5556bf1f0. The isolated indexed PS1 span workload improved about 1.55 times, with unchanged pixel and traffic results. All 13 GPU tests passed. Both Tideworks campaign comparisons matched all 224 files and all six Vault cases passed.

A 15 s capture with the right panel and audio contains 447 guest publications, zero dropped or late, 595,413 submitted triangles and 9,451,726 opaque skyline samples. Guest work measured 16.654 ms median, 23.486 ms p95 and 24.653 ms maximum. Two AI passes, three defensive moves and a 14 degree peak slip occurred in this run. The three civilian cars appeared in 285, 152 and 169 submissions respectively. Across 48 observed banks 8,162,991 bytes were populated since boot. Offline panel generation took 2.792 seconds across 450 draws. The original MP4 is 63,456,873 bytes. The smaller file is 19,800,000 bytes with matching resolution, frame count and compressed audio.

The host still trails the 30 fps target. The completed pause and recover cases ran at 23.33 and 22.31 frames per host second under concurrent load without capture. The corresponding rates for a steering replay with frame capture and with or without the panel were 21.43 and 23.33. That pair matched on state, pictures, PCM and tick count. A paced window, physical controller, peak process memory and device audio underruns remain unmeasured. Offline video plays on guest time.

Seven isolated layer tests passed. On the starting grid, clearing VDP2 changed 24,385 pixels, collapsing city UVs changed 59,153 and clearing the field atlas changed 5,393. Each intervention preserved race state and audio. The synthetic suite had 139 passes and 17 skips. Independent garage checks validated all 640 manifests and booted samples covering all cars, routes and tunes. Both launch paths and a renamed shortcut passed from outside the installation. The new guest passed steering, throttle, pause and recovery checks. A full 0.8 victory and defeat, reverse, restart and the Pro switch remain unverified in the release.

Automatic review stopped the final scenery conversion, profile optimization and extended controls run after detecting an unapproved telemetry connection. Sender and payload are unknown. The build reuses the earlier converted garage, verified route records and completed cache files. The eighth circuit retains its previous combined panorama and materials. Its relief is generated by the ST018 from older wall outlines. Junctions are decorative. No other project was changed.

## 2026-12-15 / 0.7.0

Start on Market Street with the stock RX7. The [race](pack.md) adds the Skyline, Eclipse, Supra and a Golf in traffic. The [handling model](handling.md) adds grip recovery, a brake slide and sprung weight transfer. ST018 projects four reduced [field models](fleet.md) alongside the ARM60 player model. PVR2 draws them into one depth buffer. The driver gets a chase camera, four positions and gaps, mirror, radar and a side warning. The v16 lock is unchanged. The isolated BootHush dependency is 40acad69b9e4d79ff41f1f1c7e2edb3c17d647f5. The optimized local executable SHA-256 is 78b2fb9197fb5ac22fd5a732d2556774cb12d2f7e9632a1243b803b6814205bc.

The 15 s capture contains 447 guest frames, zero late or dropped, at a 30 Hz cadence in a 1920 by 1080 H.264/AAC recording. Guest work took 18.422 ms median and 23.120 ms p95. The race counted 235 frames with all three rivals submitted, two completed AI passes, three defensive moves, three player contacts including one against a rival, and three other contacts. Maximum slip was 14 degrees. PVR2 processed 553,363 triangles, 47,656,072 texture reads and 7,633,594 visible pixels. The six layer masks preserved simulation and audio. The field mask changed 4,357 pixels at the grid. The player mask changed 12,264.

The dashboard showed 14 CPU entries and 26 active off the page. See the [per-device evidence](processors.md). Capture reported 7,442,535 distinct guest bytes populated since boot. Offline dashboard generation cost 3.037 s for 450 draws. This includes no visible window. A hidden synthetic test published 153 frames using generated messages and suppressed 229,320 samples. Physical inputs, live frame pacing, peak Windows memory and audio underruns are unmeasured for this build.

The 7.63 s comparison used the same new firmware and input across two profiled executables. All four completed trials matched on 75,947,228 ticks, 226 publications, state digest and PCM digest. Guest work measured 9.580 ms median and 22.372 ms p95 with no late frames. The results below are individual headless observations. The series stopped before three full rounds, so these figures cannot establish a precise speedup or collection cost.

| BootHush binary | Activity collection | Host seconds | Real-time ratio | Frames per host second |
| --- | --- | ---: | ---: | ---: |
| 0.6 package | Off | 9.335 | 0.817 | 24.21 |
| 0.7 package | Off | 6.861 | 1.112 | 32.94 |
| 0.7 package | On | 6.836 | 1.116 | 33.06 |
| 0.7 package | On | 6.732 | 1.133 | 33.57 |

The 144-test port suite passed, followed by a dual-bank proximity check. Launcher checks included the relocated shortcut and stale neighbors. The garage audit covered 640 combinations. Five mirror checks passed. Steering, pause, recovery, reverse, wrong way, restart and both AI settings passed. A Pro win at 78.20 s and fourth place at 88.92 s produced 3,237 and 3,207 frames respectively with no missed deadlines. State, picture and audio hashes matched with and without collection on the steering replay. The profile test retained paint and lap selections across changes of car, tune and circuit. Automatic review flagged a possible outgoing telemetry request and stopped further record, processor and benchmark trials. The end-of-race battery check and per-CPU interventions remain open for this revision.

Eleven native board groups and 12 GPU tests passed. All 224 campaign artifacts matched the earlier Tideworks baseline and six Vault tests passed. Neither the shared BootHush checkout nor Tideworks was changed.

## 2026-12-15 / 0.6.0

The v16 board renders the player vehicle as a textured mesh. The ARM60 transforms the exterior and projects the 3D mounts. PVR2 receives one header and a VRAM list per frame, rasterizes into a 640 by 480 target and composites the scene. Saturn VDP1 draws lights and plumes. ST018 and PS1 GPU project and draw the road, buildings and reflections while the 32X supplies the mirror. A keyed board adapter combines these paths. See [rendering](ta.md), [coverage](board-gaps.md) and [processor checks](processors.md).

The v16 lock is e4c331b90c729fe0df6d220ce5d0ec81ac5168347cf38ec1e691a9796d531601. The isolated BootHush worktree is at f39071b783aa91447a33908130ff7653d07dad1f. The profile-optimized executable SHA-256 is fafd80d423e60bb407f6c786c0884a096c712a1e947fbebcac11555eb10c42ce. The executable was trained on a private race. The public source alone does not include this dependency or any retail assets.

The RX7 uses 661 positions and 933 triangles, reduced from 6,261 assembled triangles. Opposite steering changed vertex positions, inverse depths and shades with identical commands and UV fields. The first course draws from 4,734 textured panels in 548 of 551 sectors. Five independent layer controls passed. Removing the car texture changed 12,264 pixels, removing only the two lamp stamps changed 739, and both retained the same race state, audio and sampled publication as the control.

The 14-second private 1920 by 1080 video contains 30 fps H.264 and 44.1 kHz AAC. The guest published 417 frames with zero dropped or late frames. PVR2 submitted 389,061 triangles, accessed 31,486,556 texture words and composited 5,007,811 nonzero pixels. Saturn issued 888 sprites. The panel showed 14 of 40 processors with 26 active off-page. The audit measured 161 of 254 IDs and all 40 processor interfaces. Five controlled processor interventions passed on v16. All-chip use remains open.

Three alternating runs of a 7.55-second drive with left and right turns gave the following medians. All nine runs had identical state, PCM, 224 guest publications and tick count, with zero missed deadlines. Guest work measured 7.34 ms median and 19.90 ms p95. Activity collection increased median wall time by 5.0%. A separate hidden-window test spent 1.023 s on 153 distinct panel paints including synchronization. The capture touched 6,438,745 distinct bytes of loaded or written guest memory. A separate 224-frame headless run with collection reached a peak Windows working set of 109,113,344 bytes (104.1 MiB). Physical audio underruns, controller handling and visible-window performance remain unmeasured. A clean rebuild reproduced the base manifest, all 640 garage manifests and their 265 unique image hashes.

| Executable and measurement | Seconds on host | Real-time ratio | Frames per host second |
| --- | ---: | ---: | ---: |
| Ordinary release, collection off | 9.259 | 0.815 | 24.19 |
| Profiled release, collection off | 7.129 | 1.059 | 31.42 |
| Profiled release, collection on | 7.486 | 1.009 | 29.92 |

The 127-test port suite and three additional synthetic mesh-layout tests passed. Eleven native board test groups passed. The garage audit verified all 640 selections and booted samples covering every car, course and tune. The direct, garage and relocated launchers passed, including a renamed copy beside stale scripts. Steering, braking, reverse, restart, recovery, pause, wrong-way detection, both AI presets, a complete stock RX7 win, a persistent lap record, paint unlock, cross-course isolation and corrupt profile rejection passed. Toggling instrumentation retained identical sampled frames, PCM and state. All 224 campaign artifacts matched the Tideworks baseline and all six Vault checks passed against the packaged emulator.

## 2026-12-15 / 0.5.0

This build replaces the stand-in city and chase car from 0.4.0. The player starts on Market Street. Input includes stock geometry and material packs, wheel and exhaust mounts, the PC gauge and lettering, circuit map, sky, pavement and static track meshes. The RX7 assembly has 6,261 indexed triangles. VDP1 displays eleven prelit steering angles with guest-selected lighting and effects. The ST018 projects 6,879 textured panels distributed across 548 of the 551 sectors. The three empty sectors have no qualifying upright surfaces. See [display checks](visuals.md) and [coverage](board-gaps.md).

The v15 lock SHA-256 is 9c832de6bd705f9b07819cbb9d1bcb6582bc0522360e10eb9dbf7039d6f3de3b. Local BootHush 09471a7845031f452003e0579ef217e963476928 includes indexed PS1 rasterization and a bounded VDP1 sprite model. The executable SHA-256 is f5f1ee868e043d2d0d234d45cc130be35133919f4a1ebf79341f57f9663f9f26. Profile training used a fresh private race.

The 14-second movie has a 1920 by 1080 canvas, 30 samples per second and 44.1 kHz AAC. BootHush published 417 guest frames, no drops, through a 640 by 480 PVR2 scanout. VDP1 consumed 2,139 sprites and exposed 5,645,316 pixels over 417 swaps. The overview pinned three processors and showed 26 active processors off the first page. The board audit found 161 measured IDs among 254. These include 39 executing instruction streams, 209 GTE commands and reads, 36 sound sources and four displays. 26 devices lack a backend and 67 lack a qualifying signal. Activity does not establish causal use.

Seven-second controlled real-data runs held the two changed processors separately. Freezing ST018 projection changed frame 84 without changing distance. Removing ARM60 throttle changed frame 99 and reduced travel from 74.55 to -1.60 m. The full v14 synthetic intervention results remain historical. They do not qualify the remaining 38 roles on v15.

The 109-test suite passed after correcting a tiny-cache-entry length check. Full-lock steering previously selected an invalid twelfth view and is covered by regression. All 640 manifests passed the garage audit, with boot samples covering every car, track and tune. All three launchers passed, including the renamed shortcut beside stale scripts. Accelerating, steering, pause, restart, recovery, reverse, wrong way, Club and Pro selection, save corruption and a full RX7 win passed. That win recorded a best lap and unlocked a paint choice. Monitor-on and monitor-off runs produced identical sampled frames, state and audio. Nine native board test groups passed. All 224 Tideworks campaign artifacts matched the original in both instrumented and uninstrumented runs of the released executable. All six Vault tests passed.

Three alternating 5.9-second runs using the same guest code measured 0.881x on the earlier synthetic-profiled v15 emulator, 1.037x on the new build without collection and 0.971x with collection. This comparison includes both the renderer and profile changes. The respective median wall times were 6.698, 5.688 and 6.076 s. All nine runs published 174 frames with identical state, ticks and audio. Modeled work per guest frame measured 6.080 ms median and 7.648 ms p95, with no late frames. A separate hidden test measured 863.5 ms over 153 panel draws, including synchronization. In the film 3,051,699 distinct bank bytes were loaded or written. Visible desktop pacing, audio underruns and physical controller handling remain unverified.

## 2026-12-15 / 0.4.0

The v14 lock SHA-256 is be0f7ca1f0cebaa348dd182d6eb95ff077a87efa6bbff42e7ffc734ebedf4dd3. BootHush build 4027ec1e4edf50e2f23468a4377dc0312c3fc7b3 used LLVM profile data from a synthetic v14 race. Executable SHA-256 is 77070a9f38cf4b2e461ae3332da9c1c3dae96400c57edd04c0da35fbd9c1ab98.

ARM60 draws the rear view while ST018 projects the forward road. The 32X VDP reads a 28-line table and a direct-color view of the route and trailing cars. It swaps two 128 KiB banks. The board overlays a keyed 128x28 crop at 2x on the main PVR2 output. Five replay stops checked the 14,176 opaque pixels, 160 keyed pixels, 224 neighbors, bank swaps, retention, idle input and overlay suppression. Those checks also passed with the new Pro option present and Club selected.

In the 14-second recording the game published 417 native 640x480 frames. The video contains 420 samples at 30 fps, 1920x1080 and 44.1 kHz audio. The VDP performed 315 swaps and composited 4,465,440 visible mirror pixels. The overview showed 14 of 40 active processors and counted 26 off-page. The activity audit found 158 measured IDs among 254. These include 39 independent processors, GTE, 36 nonzero sound sources, 45 memory banks, 3 displays, 30 bridges, 3 bus/reset controls and 1 input. There were 27 unsupported IDs and 69 without a qualifying observation. Activity alone cannot prove causal contribution.

All 40 processor interventions passed across 43 synthetic v14 runs before adding the optional Pro setting. See [results](processors.md). The final version passed 72 port tests, all 640 garage manifest checks, moved and direct launcher tests, profile restore and an RX7 win. The emulator passed 8 native board groups, 33 contract cases and dual-ARM video tests. All 224 campaign artifacts matched the earlier Tideworks baseline, and all six Vault tests passed.

In Pro, selected with E, F, R in succession, the rival's nominal speed limit rises from 41 to 60 m/s. The braking and cornering limits also rise, and rail contact reduces player speed. Holding throttle won in 88.40 s with 19 contacts and a 251 m lead. This is still too easy. The second driver steered, braked, used nitrous, passed both splits and lost after 94.08 s with 22 contacts. Both runs recorded zero missed deadlines. Direct and garage builds can differ in audio timing even with matching driving telemetry. Repeat runs within a configuration are deterministic.

Nine alternating 5.9-second RX7 runs agreed on inspected state, frame count, PCM and ticks. Ordinary Release achieved 0.962x real time, profiled Release 1.190x without collection and 1.074x with it. Collection increased median wall time by 10.7% under concurrent load. Guest work measured 12.642 ms median and 14.542 ms p95, zero late frames. The final probe showed 1,807,938 distinct bytes loaded or written. A separate hidden test took 585.4 ms for 162 panel paintings and GDI flushes, or 3.61 ms per draw. Live desktop pacing and speaker underruns are unverified.

Publication is pending. Shell DNS could not resolve GitHub. The authenticated connector returned 404 for the destination and cannot create repositories. All history remains local.

## 2026-12-15 / 0.3.1

The target is one 254-instance IDEA-0002 motherboard running a source adaptation of Michael Malura's re-nfsu. The v13 lock SHA-256 is `ddbf40404cd625cb835700bb5807f3c32aaa04a6bff65f0750e6cd8da6489337`. The matching unpublished BootHush code is `ce6bdf6f87bd57630bcce36de55ba18cb9ebeead` on `ports/nsfu-bh`, branched from local `92a0d143b9c5880c7f0ea1546b0a7002e52166f5`. Tideworks remains at `27110202c6c6179be5e8400a928da97d1601ae54`. Development uses an isolated checkout. Do not publish game data or recordings. See [upstream](upstream.md) for the implementation map and fidelity gaps.

| Checkpoint | Result |
| --- | --- |
| Media | Read the supplied ISO without mounting it or starting setup. Verified the distribution and extracted 408 members in a private cache. Nineteen are empty. See [media](media.md). |
| v10 | Interactive ARM60 and ST018 drive, 320×240 PS1 path. Race, controls, replay and garage tools established. |
| v11 · 0.1.0 | PVR2 display, textured 640×480 PS1 foreground, 35 executing processors, 36 synthesis devices. A first 8.3-second drive dropped from 15.5 to 8.14 seconds after reducing idle work. These two early wall times are single samples. |
| v12 | Two shared-RAM SH-2 pairs plus command-driven GTE lighting. Separate mapped offsets for secondary firmware. |
| v13 · 0.2.0 | Added scalar RSP and Jaguar GPU control and local execution. All 39 independently scheduled processors and one command coprocessor exercised. Full [processor table](processors.md) includes a 43-run synthetic experiment. No claim of full instruction coverage. |
| v13 · 0.3.0 | Shared personal file, lap times and eight circuit wins. Additional paint choices after the first and fourth distinct wins. The ARM60 interprets the record area. BootHush only persists a bounded RAM slice. |
| v13 · 0.3.1 | LLVM profile-guided build trained on the synthetic board. Uses the same v13 game inputs and firmware as 0.3.0. |

## Verification

- RX7 / 1001 with the 40-processor configuration won on throttle in 88.35 race seconds, with 19 contacts and 3,297 frames across the 110-second replay. An idle start lost at 136.50 race seconds, with 4,707 frames across the 157-second replay. Neither missed a guest deadline. The wall times varied with concurrent builds. The win is too easy. The model needs stronger steering, braking and rival demands.
- The records build completed a second 100-second win replay. Verified the first unlock, best lap reload, separate circuit records, paint and lap settings across car changes, and rejection of a damaged test save. No user profile is used in qualification.
- The garage audits 640 manifests. Sample starts include all 20 cars, eight circuits and four tunes. These are 300 ms smoke tests. Full races for all combinations remain open.
- Hidden launcher checks use a renamed Start in an unrelated Downloads folder beside invalid launchers. The direct launcher and moved shortcut must produce the same JSON. The control suite compares different steering, throttle, reversing, wrong-way detection, pause, restart and recovery. Identical steering replays with and without panel observation must produce identical state, sampled image sequence and PCM digests.
- The recorded 14-second RX7 drive had 417 published game frames, 420 samples in a 30 fps 1920×1080 stream, 44.1 kHz audio, 36 nonzero sources and no mix clipping. The overview showed 14 processor rows with three pins, 40 active entries, 26 active off-page and 43 memory banks. The [board audit](board-gaps.md) lists the entire topology. In the recording, 155 distinct IDs had measurable signals, 71 lacked qualifying observations and 28 lacked backends. Signals alone cannot certify that all 155 affect play.
- All 65 port tests passed with private media and garage checks enabled. All 36 BootHush CTest groups passed with the release build. The large Python group ran 401 cases and skipped 32 unavailable or optional cases. Link-fixture creation is restricted on the development PC. The original Tideworks campaign's 224 evidence files matched across instrumented and baseline runs, with 1,091 published frames and zero drops. All six Vault cases passed. Keep those tests isolated and headless.

## Timings

A three-pass alternating 5.9-second RX7 drive measured 5.646 s median wall time on the ordinary release executable and 4.720 s on the profiled executable, with 174 publications each. State, PCM digest and tick count agreed. Guest work including drawing measured 12.322 ms median and 13.857 ms p95 with zero late frames. This measures modeled work between the start of an update and publish. Game cadence is 33.33 ms. The ordinary release executable measured 5.804 s with activity collection versus 5.646 s without it in this series. Rendering the panel has additional cost. A separate hidden GDI test painted 144 distinct frames, taking 651 ms inside panel drawing and synchronization. It suppressed audio output. Host audio underruns, physical controller response, visible DPI behavior and interactive scanout require human testing.

## Next run

Use a network-isolated local test environment for the remaining checks. From the repository root with a fresh private output path, the full processor experiment is as follows.

```powershell
python -B scripts/causal.py --boothush ..\boothush-nsfu-platform --data ..\.nsfu-bh-local\media\data --records --v18 --crew --ensemble --exe ..\.nsfu-bh-local\NSFU-BH-0.9.0\boothush.exe --parallel 2 --out ..\.nsfu-bh-local\proof-v18-next
```

Keep the 40 processor tests distinct from non-CPU work. The 32X framebuffer pair, Saturn VDP1, its VRAM and the Saturn low work bank now have measured effects. Next, verify the remaining control cases, close the host frame-time gap and complete the 1008 skyline conversion. Other open work includes remaining video devices, programmable add-ons, exact collision surfaces, richer AI, event types, full career, recorded media and real-world pacing. The game package is private. No public push is established by this log.
