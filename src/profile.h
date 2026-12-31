/* SPDX-License-Identifier: Apache-2.0
 * Eight-circuit challenge and personal records. All decisions run on ARM60.
 * The optional board battery supplies 1024 persisted bytes at 0x1a0000. */
#pragma once
#include "career.h"
#include "options.h"
#include "bodywork.h"
#include "quick.h"
#include "stats.h"
#include "name.h"
#define RECORD_MAGIC 0x0142484eU
/* The circuits, the same in reverse, the sprints and those in reverse. A
 * course that crosses its line again has a Drift Attack too. */
enum { RECORD_CIRCUITS=8, RECORD_DRIFTS=16, RECORD_COURSES=32 };
/* Six drag strips, the same in reverse, and eight drift tracks of one to three laps. */
enum { RECORD_STRIPS=12, RECORD_YARDS=8, RECORD_LONGEST=60*60*30, RECORD_MOST=999999 };
typedef struct {
    unsigned magic, paint, laps, wins, finishes, beaten;
    unsigned best[8];
    // Append only. Existing 0.10 profiles have zeroes in the reserved tail.
    unsigned drift_best[8];
    unsigned track_1302[3];
    unsigned drag_best[2];
    unsigned menu_car, menu_tune, menu_pro; // Of front.h. The car counts from one. Tune 4 is the mix. The last one is the usual skill in quick.h.
    // The courses behind the first eight.
    unsigned more_best[RECORD_COURSES-RECORD_CIRCUITS];
    unsigned more_drift[RECORD_DRIFTS-RECORD_CIRCUITS];
    unsigned more_beaten;
    // The strips behind 1201 and the drift tracks beside 1302.
    unsigned more_drag[RECORD_STRIPS-1][2];
    unsigned more_track[RECORD_YARDS-1][3];
    // The player's own mix of parts for every car of the menu, as in parts.h.
    unsigned mix[24];
    Career career;
    unsigned options, keys; // Of options.h. The keys are those of the first eight actions.
    // The look of every car of the menu, and the one in the career. See looks.h.
    unsigned look[24];
    CareerLooks dress;
    // The parts that every car of the menu wears, and the one in the career. See bodywork.h.
    uint32_t coat[24][2];
    CareerCoat shell;
} Records;
_Static_assert(sizeof(Records)<=1024,"record page too small");
#define RECORDS ((volatile Records *)0x1a0000u)

/* What follows in the save of hub.py's game, whose drive keeps more than the battery of v19. */
typedef struct {
    unsigned magic;
    unsigned layer[24][4]; // The vinyls on every car of the menu, and on the one in the career. See livery.h.
    unsigned own[4];
    unsigned style;        // The player's points of style.h, from all races.
    unsigned sticker[24][7]; // The stickers on every car, in the same way. See sticker.h.
    unsigned own_sticker[7];
    unsigned songs[2];     // What the player has changed in the list of songs, two bits each. See songs.h.
    unsigned volumes;      // Four bits for each volume of voices.h, as the distance to the usual one.
    unsigned turns;        // Whose turn it is in that list, eight bits for the menu and eight for the races.
    unsigned movies, seen; // A bit for each movie that the player has turned off, and for each that the career has shown. See movies.h.
    unsigned keys;         // Of the actions that only the menu's board has, in options.h.
    unsigned quick[QUICK_KINDS]; // What the player has changed about the quick races. See quick.h.
    Stats stats;           // All races so far.
    unsigned accent[24];   // The paint of single parts on every car of the menu, and on the one in the career. See looks.h.
    unsigned own_accent;
    CareerPrizes prizes;   // The unique parts that the player has won in the career.
    char name[NAME_BYTES]; // The player's name. See name.h.
    unsigned issues;       // A bit for each magazine that the player has in the career. See papers.h.
    unsigned fresh;        // Those that the player has not looked at yet.
    unsigned player;       // The place of the one who plays, among all of players.h.
} Extras;
#define EXTRAS_MAGIC 0x3145484eU /* NHE1 */
enum { PLAYERS_MOST=8 };
#define EXTRAS ((volatile Extras *)0x1a0400u)
_Static_assert(sizeof(Extras)<=3072,"the save is too small");
static inline void extras_open(volatile Extras *e) {
    if (e->style>STYLE_RICHEST) e->style=0;
    if (e->player>=PLAYERS_MOST) e->player=0;
    if (e->magic==EXTRAS_MAGIC) { name_check(e->name); return; }
    for (unsigned i=0;i<sizeof(Extras)/4;i++) ((volatile unsigned *)e)[i]=0;
    e->magic=EXTRAS_MAGIC;
}
/* The keys that the player chose. The extras are only there on the menu's board. */
static inline KeyMap record_keys(const volatile Records *p,const volatile Extras *e) {
    KeyMap map={{p->keys,e?e->keys:0}};
    return map;
}
/* Whoever has no valid map gets the usual keys. Without the extras that is also one with a key of their actions. */
static inline void record_open_keys(volatile Records *p,volatile Extras *e) {
    if (keys_valid(record_keys(p,e))) return;
    p->keys=0;
    if (e) e->keys=0;
}

/* 1001 to 1008 are circuits and 1102 to 1109 sprints. In reverse they start
 * with a two. */
static inline int record_index(const char *name) {
    if ((name[0]!='1' && name[0]!='2') || (name[1]!='0' && name[1]!='1') || name[2]!='0') return -1;
    int first=name[1]=='0'?'1':'2';
    if (name[3]<first || name[3]>first+7 || name[4]) return -1;
    return name[3]-first+(name[0]=='2'?8:0)+(name[1]=='1'?16:0);
}
static inline volatile unsigned *record_best(volatile Records *p,int index) {
    return index<RECORD_CIRCUITS?p->best+index:p->more_best+index-RECORD_CIRCUITS;
}
static inline volatile unsigned *record_drifts(volatile Records *p,int index) {
    return index<RECORD_CIRCUITS?p->drift_best+index:p->more_drift+index-RECORD_CIRCUITS;
}
/* 1201, 1202, 1206, 1207, 1210 and 1214. In reverse they start with a two. */
static inline int record_strip(const char *name) {
    static const char tracks[]="010206071014";
    if ((name[0]!='1' && name[0]!='2') || name[1]!='2' || !name[2] || !name[3] || name[4]) return -1;
    for (int i=0;i<RECORD_STRIPS/2;i++)
        if (name[2]==tracks[2*i] && name[3]==tracks[2*i+1]) return i+(name[0]=='2'?RECORD_STRIPS/2:0);
    return -1;
}
/* The best run on Club and on Pro. */
static inline volatile unsigned *record_run(volatile Records *p,int strip,int pro) {
    return strip?p->more_drag[strip-1]+pro:p->drag_best+pro;
}
/* 1301 to 1308. */
static inline int record_yard(const char *name) {
    if (name[0]!='1' || name[1]!='3' || name[2]!='0' || name[3]<'1' || name[3]>'8' || name[4]) return -1;
    return name[3]-'1';
}
/* The most points in a drift event of one to three laps. */
static inline volatile unsigned *record_points(volatile Records *p,int yard,int laps) {
    return (yard==1?p->track_1302:p->more_track[yard-(yard>1)])+laps-1;
}
static inline int record_won(volatile Records *p,int index) {
    return index<RECORD_CIRCUITS?p->beaten>>index&1:p->more_beaten>>(index-RECORD_CIRCUITS)&1;
}
static inline unsigned trophies(unsigned beaten) {
    unsigned total=0;
    for (unsigned i=0;i<8;i++) total+=(beaten>>i)&1;
    return total;
}
static inline unsigned paint_count(unsigned beaten) {
    return 2+(beaten!=0)+(trophies(beaten)>=4);
}
static inline void record_open(volatile Records *p) {
    if (p->magic!=RECORD_MAGIC) {
        p->paint=p->wins=p->finishes=p->beaten=0;
        p->laps=1;
        for (int i=0;i<8;i++) p->best[i]=p->drift_best[i]=0;
        p->menu_car=p->menu_tune=p->menu_pro=p->more_beaten=0;
        for (int i=RECORD_CIRCUITS;i<RECORD_COURSES;i++) {
            *record_best(p,i)=0;
            if (i<RECORD_DRIFTS) *record_drifts(p,i)=0;
        }
        for (int i=0;i<2*RECORD_STRIPS;i++) *record_run(p,i>>1,i&1)=0;
        for (int i=0;i<RECORD_YARDS;i++) for (int laps=1;laps<4;laps++) *record_points(p,i,laps)=0;
        for (int i=0;i<24;i++) p->mix[i]=0;
        for (unsigned i=0;i<sizeof(Career)/4;i++) ((volatile unsigned *)&p->career)[i]=0;
        p->options=p->keys=0;
        for (int i=0;i<24;i++) p->look[i]=0;
        for (unsigned i=0;i<sizeof(CareerLooks)/4;i++) ((volatile unsigned *)&p->dress)[i]=0;
        for (int i=0;i<48;i++) p->coat[i>>1][i&1]=0;
        for (unsigned i=0;i<sizeof(CareerCoat)/4;i++) ((volatile unsigned *)&p->shell)[i]=0;
        p->magic=RECORD_MAGIC;
    }
    for (int i=0;i<2*RECORD_STRIPS;i++)
        if (*record_run(p,i>>1,i&1)>RECORD_LONGEST) *record_run(p,i>>1,i&1)=0;
    for (int i=0;i<RECORD_YARDS;i++) for (int laps=1;laps<4;laps++)
        if (*record_points(p,i,laps)>RECORD_MOST) *record_points(p,i,laps)=0;
    p->beaten &= 255;
    p->more_beaten &= (1u<<(RECORD_COURSES-RECORD_CIRCUITS))-1;
    if (p->menu_tune>4) p->menu_tune=0;
    for (int i=0;i<24;i++) p->mix[i] &= 0x7ffffff;
    p->menu_pro &= 1;
    p->options &= OPTION_ALL;
    if (!p->laps || p->laps>3) p->laps=1;
    if (p->paint>=paint_count(p->beaten)) p->paint=0;
    for (int i=0;i<RECORD_COURSES;i++) {
        if(*record_best(p,i)>RECORD_LONGEST) *record_best(p,i)=0;
        if(i<RECORD_DRIFTS && *record_drifts(p,i)>486000) *record_drifts(p,i)=0;
    }
}
static inline int record_drift(volatile Records *p,int index,unsigned points) {
    if ((unsigned)index>=RECORD_DRIFTS || points>486000 || points<=*record_drifts(p,index)) return 0;
    *record_drifts(p,index)=points;
    return 1;
}
static inline void record_lap(volatile Records *p,int index,int ticks) {
    if ((unsigned)index>=RECORD_COURSES || ticks<=0) return;
    volatile unsigned *best=record_best(p,index);
    if (!*best || (unsigned)ticks<*best) *best=(unsigned)ticks;
}
static inline void record_finish(volatile Records *p,int index,int place) {
    if ((unsigned)index>=RECORD_COURSES || (place!=1 && place!=2)) return;
    if (p->finishes<999999) ++p->finishes;
    if (place==1) {
        if (p->wins<999999) ++p->wins;
        if (index<RECORD_CIRCUITS) p->beaten|=1u<<index;
        else p->more_beaten|=1u<<(index-RECORD_CIRCUITS);
    }
}
