/* SPDX-License-Identifier: Apache-2.0
 * The sound memory of board v21, which two processors share. The race program
 * on the ARM60 decides what is heard and writes it to the desk below, once in
 * every picture. mixer.c on the ARM7 plays it with the 64 channels of the
 * Dreamcast's sound chip. The media drive brings the sounds in groups, and
 * the songs in small pieces. scripts/soundbank.py writes the groups and reads
 * the numbers of this file. */
#pragma once
#include <stdint.h>

/* Places in the sound memory. The program of the ARM7 starts at zero. */
#define SOUND_BASS 0x6000u         /* The bass of music.py: two registers for each of its two channels on every tick. */
#define SOUND_WAVES 0x7000u        /* One turn of each wave that it plays, 256 samples long. */
#define SOUND_DESK 0x8000u
#define SOUND_REPORT 0x8400u
#define SOUND_LEFT 0x10000u        /* The song that plays: a ring of samples for each side of it, */
#define SOUND_RIGHT 0x17000u
#define SOUND_SONG 0x20000u        /* and before that a ring of sectors, as xa.h describes them. */
#define SOUND_FIRST 0x60000u       /* The groups. */
#define SOUND_END 0x1fe000u        /* Behind it lies the stack of the ARM7. */
#define SOUND_STACK 0x1ff000u
enum { SONG_SAMPLES=512*28, SONG_RING=128 }; /* In each of the two, 0.65 seconds, and the sectors in the other one, 11 seconds. */

enum { GROUP_COMMON, GROUP_RIVALS, GROUP_ENGINE, GROUP_TYRES, GROUP_NITROUS, SOUND_GROUPS };
/* What each group holds, in this order. A loop has the same length on every pass. */
enum { TONE_UP, TONE_DOWN, TONE_LEFT, TONE_RIGHT, TONE_SELECT, TONE_BACK, TONE_NOTICE,
       SOUND_WIND, SOUND_SCRAPE, SOUND_WALL, SOUND_CAR=SOUND_WALL+3, COMMON_SOUNDS=SOUND_CAR+3 };
/* The loops of the engine, and as many of its exhaust: a slow and a fast one while the car coasts, then the same two on
 * the throttle. */
enum { ENGINE_FAMILIES=4, ENGINE_LEVELS=4, ENGINE_LOOPS=4 };
enum { SOUND_ENGAGE=2*ENGINE_LOOPS, SOUND_RELEASE, ENGINE_SOUNDS };
enum { SOUND_SIDE, SOUND_SPIN, TYRE_SOUNDS };
enum { SOUND_BURN, SOUND_BURNT, SOUND_IGNITE, NITROUS_SOUNDS };

typedef struct {
    unsigned at;                   /* Its samples, in bytes behind the start of its group. */
    uint16_t start, end;           /* The loop, in samples. A sound that plays once has no loop: start is end. */
    uint16_t rate;                 /* 32,768 for 44,100 samples a second. */
    uint8_t format, level;         /* How the chip reads it, and how loud it is beside the others, up to 255. */
    unsigned speed;                /* The engine speed at which a loop was recorded, in quarters of a turn per minute. */
} Sound;
typedef struct {
    unsigned magic, count;
    unsigned curves;               /* The EngineCurves of an engine, in bytes behind the start of the group. */
    unsigned spare;
    Sound sound[ENGINE_SOUNDS>COMMON_SOUNDS?ENGINE_SOUNDS:COMMON_SOUNDS];
} SoundGroup;
/* How an engine changes from standstill to its redline, in even steps. */
enum { CURVE_STEPS=64, ENGINE_SIDES=2, ENGINE_PAIRS=2 };
typedef struct {
    unsigned turn[ENGINE_SIDES*ENGINE_LOOPS]; /* 1<<30 divided by the speed of each loop. */
    uint16_t speed[CURVE_STEPS+2];            /* How fast it sounds, like Sound.speed. The last one only fills a word. */
    uint8_t loud[ENGINE_SIDES][ENGINE_PAIRS][CURVE_STEPS+4]; /* How loud a pair of loops is. The last three only fill words, */
    uint8_t slow[ENGINE_SIDES][ENGINE_PAIRS][CURVE_STEPS+4]; /* and here too. This is the share of its slow loop. */
} EngineCurves;
#define SOUND_MAGIC 0x3147534eu    /* "NSG1" */

/* What is heard now. Levels go up to 255, and a pan is what the chip takes: 0 for the middle, 1 to 15 for the
 * right and 17 to 31 for the left. */
enum { LOOP_WIND, LOOP_SCRAPE, LOOP_SIDE, LOOP_SPIN, LOOP_BURN, SOUND_LOOPS };
enum { VOLUME_EFFECTS, VOLUME_ENGINE, VOLUME_TYRES, VOLUME_MUSIC };
enum { SOUND_RIVALS=2, SOUND_SHOTS=16 };
typedef struct {
    unsigned frame;                /* Written last. The ARM7 reads the desk when it changes. */
    unsigned ready;                /* A bit for each group that is complete. */
    unsigned at[SOUND_GROUPS];     /* Where each group starts. */
    unsigned volume;               /* A byte for each of the four volumes. */
    unsigned engine;               /* Its speed, 65,535 at the redline. Above 16 bits the throttle, above 24 the level. */
    unsigned rival[SOUND_RIVALS];  /* The speed like Sound.speed, above 16 bits the level, above 24 the pan, above 29 the family. */
    unsigned loop[SOUND_LOOPS];    /* The pitch, 16,384 as recorded. Above 16 bits the level, above 24 the pan. */
    unsigned shots;                /* How many sounds that play once were asked for so far. */
    unsigned shot[SOUND_SHOTS];    /* The latest of them: a sound, above 8 bits its group, above 16 the level, above 24 the pan. */
    /* The ARM7 looks at these all the time. Whoever changes the song sets packed to zero before that. */
    unsigned song;                 /* How many songs were started so far. */
    unsigned packed;               /* How many sectors of this one the ring has had. The report says when it is free for them. */
    unsigned music;                /* How loud it is, up to 65,535. */
} Desk;
typedef struct {
    unsigned frame;                /* Of the last desk that it has read. No group is in use that was not ready there. */
    unsigned shots, voices;        /* What it has played so far. */
    unsigned longest;              /* The most samples between two looks at its clock. */
    unsigned song;                 /* The last song that it knows of. Nothing in the ring is of any other. */
    unsigned taken;                /* The sectors of this one that it has unpacked. */
    unsigned empty;                /* The frames of silence that had to follow since then, */
    unsigned gaps;                 /* and all of those that the song went on after. */
} Report;
_Static_assert(sizeof(Sound)==16 && sizeof(Desk)<=SOUND_REPORT-SOUND_DESK,"sound layout");
