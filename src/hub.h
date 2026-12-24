/* SPDX-License-Identifier: Apache-2.0
 * One boot for every course, on board v20. The media drive holds one race
 * program per course, with its scenery, and one mesh per car. A loader and
 * the session below live in race RAM that no race program uses.
 * scripts/hub.py writes the disc and the first session. Without a session,
 * as on board v19, a race program goes straight to its race. */
#pragma once

#define HUB_LOADER 0x1b0000u
#define HUB_SESSION 0x1b1000u
#define HUB_RUN 0x1b1100u          /* The event of the career on its way. See career_race.h. */
#define HUB_CATALOGUE 0x1b2000u
#define HUB_CAREER 0x1b8000u       /* The career's table of events. See career.h. */
#define HUB_KIT 0x1c0000u          /* The car being fitted: body, then its tunes. */
#define HUB_ROWS 0x1c3000u         /* Behind them, the sectors with its mix of parts. See parts.h. */
#define HUB_TEXT 0x1c4000u         /* A sector with the briefings of four events. */
#define HUB_STATE_END 0x18f000u    /* Race state that a new program expects to be zero. */
#define HUB_STACK 0x1ffff0u
#define HUB_MAGIC 0x3142484eu      /* "NHB1" */
#define HUB_DRIVE(reg) PORT(0x1a000000u+(reg))

enum { HUB_PARTS=6, HUB_COURSES=64, HUB_CARS=24, HUB_TUNES=4, HUB_POINTS=96,
       HUB_BODY_BYTES=8192, HUB_TUNE_BYTES=1024, HUB_PENDING=8, HUB_ANY=255,
       HUB_SURFACE=2, HUB_PICTURES=5,  /* Parts of a course: the texture pages and what they are loaded from. */
       HUB_OWN=HUB_TUNES };        /* The tune behind the last one is the player's own mix of parts. */

/* A run of sectors and the memory that it belongs in. */
typedef struct { unsigned lba,sectors,target,offset; } HubLoad;
typedef struct {
    char name[8], title[24];
    unsigned event;                /* The first event of race.c that it carries. */
    unsigned metres, points;
    HubLoad part[HUB_PARTS];       /* The race program, then its scenery. */
    uint8_t map[HUB_POINTS][2];
} HubCourse;
typedef struct {
    char name[12];
    unsigned tunes;
    HubLoad mesh, kit, mixes;      /* Without a table of parts, mixes has no sectors. */
} HubCar;
typedef struct {
    unsigned magic, sectors, courses, cars;
    HubCourse course[HUB_COURSES];
    HubCar car[HUB_CARS];
    HubLoad career, briefings;     /* Without a career, career has no sectors. */
} HubCatalogue;
enum { HUB_INDEX_SECTORS=(sizeof(HubCatalogue)+2047)/2048 };
typedef struct {
    unsigned magic;
    unsigned boots, frames, late;  /* Programs started, and the totals of the finished ones. */
    unsigned racing;               /* The next program skips the menu. */
    unsigned course, wanted;       /* In memory, and asked of the loader. */
    unsigned event, pro;
    unsigned car, tune;            /* The player's choice. */
    unsigned mesh, mesh_car;       /* Offset in PVR2 memory of the mesh on display, and its car. */
    unsigned kit_car;              /* Whose parts lie at HUB_KIT. */
    unsigned fitted;               /* Whose tune the race reads, as front_choice() says it. */
    unsigned error;                /* Drive error of the last load. */
    unsigned have[HUB_PARTS];      /* First sector of each part in memory. */
} HubSession;

#define HUB ((volatile HubSession *)HUB_SESSION)
#define HUB_DISC ((const HubCatalogue *)HUB_CATALOGUE)
_Static_assert(sizeof(HubCourse)==332 && sizeof(HubCar)==64,"catalogue layout");
_Static_assert(HUB_CATALOGUE+HUB_INDEX_SECTORS*2048<=HUB_CAREER,"the catalogue reaches the career");
_Static_assert(HUB_KIT+HUB_BODY_BYTES+HUB_TUNES*HUB_TUNE_BYTES<=HUB_ROWS,"the kit reaches the parts");

/* What a finished race program says about itself. The builder reads it. */
typedef struct {
    char magic[8], name[8];
    unsigned event, count, map;    /* map is the address of radar_nodes. */
} HubProgram;

/* The drive copies sectors on its own. Start one read, then poll. */
static void hub_start(const HubLoad *part,unsigned target,unsigned offset) {
    HUB_DRIVE(0x10)=part->lba; HUB_DRIVE(0x14)=part->sectors;
    HUB_DRIVE(0x18)=target; HUB_DRIVE(0x1c)=offset;
    FENCE();
    HUB_DRIVE(0x20)=1;
}
/* Zero, a drive error, or HUB_PENDING while the last command still runs. */
static unsigned hub_result(void) {
    if(HUB_DRIVE(0x04)&1) return HUB_PENDING;
    FENCE();
    return HUB_DRIVE(0x08);
}
static unsigned hub_wait(void) {
    unsigned error;
    while((error=hub_result())==HUB_PENDING) IDLE();
    return error;
}
static unsigned hub_read(const HubLoad *part) {
    unsigned error=0;
    for(int i=0;i<3;i++) {
        hub_start(part,part->target,part->offset);
        error=hub_wait();
        if(!error) break;
    }
    return error;
}
