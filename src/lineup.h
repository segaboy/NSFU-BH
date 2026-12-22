/* SPDX-License-Identifier: Apache-2.0
 * Who takes part in a race. A quick race has three rivals of one skill, Club
 * or Pro, and three civilian cars. The career brings its own, see
 * career_race.h. A skill in between blends what Club and Pro rivals do. */
#pragma once
enum { SKILL_CLUB=0, SKILL_PRO=256 };
static struct {
    int rivals, civilians;   /* The others stay off the street. */
    int skill[3];
    const char *name[3];
    int band;                /* How hard the rivals close a gap to the player, in 1/256. */
    int points;              /* How much of a drift zone's points they get, in 1/256. */
    int limit;               /* A race against the clock ends after so many ticks. Zero for none. */
    int dry;                 /* No nitrous on board. */
} lineup;

static void lineup_quick(int pro) {
#ifdef NSFU_DRIFT_COURSE
    static const char *const cars[]={"FOCUS","CIVIC","ECLIPSE"};
#else
    static const char *const cars[]={"SKYLINE","ECLIPSE","SUPRA"};
#endif
    lineup.rivals=lineup.civilians=3;
    for(int i=0;i<3;i++) {
        lineup.skill[i]=pro?SKILL_PRO:SKILL_CLUB;
        lineup.name[i]=cars[i];
    }
    lineup.band=lineup.points=256;
    lineup.limit=lineup.dry=0;
}
