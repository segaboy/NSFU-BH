/* SPDX-License-Identifier: Apache-2.0
 * Eight-circuit challenge and personal records. All decisions run on ARM60.
 * The optional board battery supplies 1024 persisted bytes at 0x1a0000. */
#pragma once
#define RECORD_MAGIC 0x0142484eU
/* The circuits, the same in reverse, the sprints and those in reverse. A
 * course that crosses its line again has a Drift Attack too. */
enum { RECORD_CIRCUITS=8, RECORD_DRIFTS=16, RECORD_COURSES=32 };
typedef struct {
    unsigned magic, paint, laps, wins, finishes, beaten;
    unsigned best[8];
    // Append only. Existing 0.10 profiles have zeroes in the reserved tail.
    unsigned drift_best[8];
    unsigned track_1302[3];
    unsigned drag_best[2];
    unsigned menu_car, menu_tune, menu_pro; // Of front.h. The car counts from one.
    // The courses behind the first eight.
    unsigned more_best[RECORD_COURSES-RECORD_CIRCUITS];
    unsigned more_drift[RECORD_DRIFTS-RECORD_CIRCUITS];
    unsigned more_beaten;
} Records;
_Static_assert(sizeof(Records)<=1024,"record page too small");
#define RECORDS ((volatile Records *)0x1a0000u)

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
        for(int i=0;i<3;i++) p->track_1302[i]=0;
        p->drag_best[0]=p->drag_best[1]=0;
        p->menu_car=p->menu_tune=p->menu_pro=p->more_beaten=0;
        for (int i=RECORD_CIRCUITS;i<RECORD_COURSES;i++) {
            *record_best(p,i)=0;
            if (i<RECORD_DRIFTS) *record_drifts(p,i)=0;
        }
        p->magic=RECORD_MAGIC;
    }
    for(int i=0;i<3;i++) if(p->track_1302[i]>999999) p->track_1302[i]=0;
    for(int i=0;i<2;i++) if(p->drag_best[i]>60*60*30) p->drag_best[i]=0;
    p->beaten &= 255;
    p->more_beaten &= (1u<<(RECORD_COURSES-RECORD_CIRCUITS))-1;
    p->menu_tune &= 3;
    p->menu_pro &= 1;
    if (!p->laps || p->laps>3) p->laps=1;
    if (p->paint>=paint_count(p->beaten)) p->paint=0;
    for (int i=0;i<RECORD_COURSES;i++) {
        if(*record_best(p,i)>60*60*30) *record_best(p,i)=0;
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
