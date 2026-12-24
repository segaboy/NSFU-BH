/* SPDX-License-Identifier: Apache-2.0
 * Who drives in the next race, on board v20: three rivals and three cars of
 * the traffic out of the list of the disc. The menu loads them while the
 * player looks at the page of the race. See field.h for their places. */
#pragma once
_Static_assert(HUB_RIDERS==FIELD_CARS && HUB_RIDE_SECTORS*2048==0x25800,"cars of a race");

static const HubRide *rider(int i) {
    unsigned place=HUB->next[i];
    return CAST->ride+place-!!place;
}
/* Its colour on the map and in the mirror, or the given one for a car of the images. */
static unsigned rider_mark(int i,unsigned first) { return JOB->riders?rider(i)->mark&0xffffff:first; }
/* A quick race calls its rivals by their models. */
static void riders_name(void) {
    if(JOB->riders) for(int i=0;i<FIELD_RIVALS;i++) {
        unsigned car=rider(i)->where>>24;
        if(car<HUB_DISC->cars) lineup.name[i]=HUB_DISC->car[car].name;
    }
}

/* A number below most. It depends on the moment at which the player opens a page. */
static unsigned rider_dice(unsigned most) {
    static unsigned seed;
    seed=(seed+(unsigned)JOB->frame)*1103515245u+12345u;
    return ((seed>>16)*most)>>16;
}
/* Give a place in the race the car n of the rivals or of the traffic, or the first one behind it that no other place has. */
static void rider_take(int i,unsigned n) {
    int start=i<FIELD_RIVALS?0:FIELD_RIVALS;
    unsigned first=start?CAST->rivals:0, count=start?CAST->traffic:CAST->rivals;
    for(int j=start;j<start+FIELD_RIVALS;j++) if(j!=i && HUB->next[j]==1+first+n) {
        n=n+1<count?n+1:0;
        j=start-1;
    }
    HUB->next[i]=1+first+n;
}
/* Whether the player or a place before this one has the model of a car. */
static int rider_known(int i,const HubRide *ride) {
    unsigned model=ride->where>>24;
    for(int j=i<FIELD_RIVALS?0:FIELD_RIVALS;j<i;j++) if(rider(j)->where>>24==model) return 1;
    return model==HUB->car;
}
/* Choose the cars of the next race. own has the places of the career's rivals in the list, or HUB_ANY. */
static void riders_choose(const uint8_t *own) {
    if(!JOB->riders) return;
    for(int i=0;i<FIELD_CARS;i++) {
        const HubRide *ride=CAST->ride+(i<FIELD_RIVALS?0:CAST->rivals);
        unsigned n=0;
        if(own && i<FIELD_RIVALS && own[i]<CAST->rivals) { HUB->next[i]=1u+own[i]; continue; }
        /* Different models, if the game has enough of them. */
        for(int tries=0;tries<20;tries++) {
            if(i<FIELD_RIVALS) n=rider_dice(CAST->rivals);
            else {
                unsigned left=rider_dice(CAST->weight);
                for(n=0;n+1<CAST->traffic && left>=ride[n].mark>>24;n++) left-=ride[n].mark>>24;
            }
            if(!rider_known(i,ride+n)) break;
        }
        rider_take(i,n);
    }
}
/* The first car that the board still lacks, or -1. */
static int riders_lack(void) {
    for(int i=0;JOB->riders && i<FIELD_CARS;i++) if(HUB->ride[i]!=HUB->next[i]) return i;
    return -1;
}
/* The drive has copied a car. Its header needs the place of its page, and the ST018 has to see that it is a new one. */
static void rider_loaded(int i,unsigned ride) {
    volatile unsigned *list=(volatile unsigned *)(PVR2_VRAM_BASE+field_place(i)+FIELD_LIST);
    list[FIELD_HEAD/4+3]=0x04000000|field_place(i)>>3;
    list[3]=++HUB->rides;
    HUB->ride[i]=ride;
}
/* A car that cannot be read. The next one in the list takes part instead. */
static void rider_skip(int i) {
    unsigned first=i<FIELD_RIVALS?0:CAST->rivals, count=first?CAST->traffic:CAST->rivals, n=HUB->next[i]-first;
    rider_take(i,n<count?n:0);
}
