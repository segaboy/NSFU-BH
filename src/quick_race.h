/* SPDX-License-Identifier: Apache-2.0
 * The quick races of the menu's board with the options of quick.h, the free
 * run, and what the statistics of stats.h get from every race. */
#pragma once
static int free_laps;                    /* What the player has driven of a free run, less the lap on the way. */
static int stats_told;                   /* The statistics know about this race. */
static int style_gain;                   /* Of style_menu.h: the points of the last race. */
static void papers_race(void);           /* Of papers_menu.h. */

/* In place of the field of board v19. */
static void quick_lineup(void) {
    unsigned kind=HUB->event, word;
    if(kind>=QUICK_KINDS) return;
    word=EXTRAS->quick[kind];
    lineup.rivals=quick_rivals(kind,word);
    lineup.civilians=quick_traffic(kind,word);
    if(!quick_catching(kind,word)) lineup.band=0;
    if(HUB->pro==QUICK_SEMI) for(int i=0;i<3;i++) lineup.skill[i]=SKILL_PRO/2;
    lineup.free=kind==QUICK_FREE;
    JOB->laps=lineup.free && mode==CIRCUIT?2:quick_laps(kind,word,kind==QUICK_CIRCUIT?(int)RECORDS->laps:1);
}
/* Behind each step of a race. A free run on a circuit never gets to its second lap: the street begins again behind the line,
 * for everyone on it. So it can go on for hours. */
static void quick_step(void) {
    if(!lineup.free || !driver.lap || driver.finish) return;
    ++free_laps;
    driver.lap=0;
    driver.max_checkpoint-=5;
    driver.distance-=LENGTH;
    for(int i=0;i<PACK_PLAYER;i++) pack_cars[i].distance-=LENGTH;
    pack_publish();
}

/* The road counts once, when a race is over or when the player leaves it. */
static void stats_leave(void) {
    if(!hub_live() || stats_told || !JOB->phase) return;
    stats_told=1;
    stats_road(&EXTRAS->stats,free_laps*(LENGTH>>8)+(driver.distance>>8));
}
/* Behind the finish. A Drift Attack is not one of the PC game's events, and nobody wins against an empty street. */
static void stats_finish(void) {
    int kind=mode==DRAG?STATS_DRAG:solo?STATS_DRIFT:mode==SPRINT?STATS_SPRINT:STATS_CIRCUIT, totaled=0;
    if(!hub_live() || stats_told) return;
    stats_leave();
    if(attack || lineup.free) return;
    papers_race();
#ifdef NSFU_DRAG_COURSE
    totaled=drag.status==DR_TOTAL;
#endif
    stats_race(&EXTRAS->stats,kind,driver.finish==1 && (lineup.rivals || lineup.limit),style.item?style_gain:0,totaled);
}
static void stats_restart(void) {
    stats_leave();
    stats_told=free_laps=0;
}
