/* SPDX-License-Identifier: Apache-2.0
 * Eight-circuit challenge and personal records. All decisions run on ARM60.
 * The optional board battery supplies 1024 persisted bytes at 0x1a0000. */
#pragma once
#define RECORD_MAGIC 0x0142484eU
typedef struct {
    unsigned magic, paint, laps, wins, finishes, beaten;
    unsigned best[8];
    // Append only. Existing 0.10 profiles have zeroes in the reserved tail.
    unsigned drift_best[8];
    unsigned track_1302[3];
    unsigned drag_best[2];
    unsigned menu_car, menu_tune, menu_pro; // Of front.h. The car counts from one.
} Records;
_Static_assert(sizeof(Records)<=1024,"record page too small");
#define RECORDS ((volatile Records *)0x1a0000u)

static inline int record_index(const char *name) {
    if (name[0]!='1' || name[1]!='0' || name[2]!='0' ||
        name[3]<'1' || name[3]>'8' || name[4]) return -1;
    return name[3]-'1';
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
        p->menu_car=p->menu_tune=p->menu_pro=0;
        p->magic=RECORD_MAGIC;
    }
    for(int i=0;i<3;i++) if(p->track_1302[i]>999999) p->track_1302[i]=0;
    for(int i=0;i<2;i++) if(p->drag_best[i]>60*60*30) p->drag_best[i]=0;
    p->beaten &= 255;
    p->menu_tune &= 3;
    p->menu_pro &= 1;
    if (!p->laps || p->laps>3) p->laps=1;
    if (p->paint>=paint_count(p->beaten)) p->paint=0;
    for (int i=0;i<8;i++) {
        if(p->best[i]>60*60*30) p->best[i]=0;
        if(p->drift_best[i]>486000) p->drift_best[i]=0;
    }
}
static inline int record_drift(volatile Records *p,int index,unsigned points) {
    if ((unsigned)index>=8 || points>486000 || points<=p->drift_best[index]) return 0;
    p->drift_best[index]=points;
    return 1;
}
static inline void record_lap(volatile Records *p,int index,int ticks) {
    if ((unsigned)index<8 && ticks>0 && (!p->best[index] || (unsigned)ticks<p->best[index]))
        p->best[index]=(unsigned)ticks;
}
static inline void record_finish(volatile Records *p,int index,int place) {
    if ((unsigned)index>=8 || (place!=1 && place!=2)) return;
    if (p->finishes<999999) ++p->finishes;
    if (place==1) {
        if (p->wins<999999) ++p->wins;
        p->beaten|=1u<<index;
    }
}
