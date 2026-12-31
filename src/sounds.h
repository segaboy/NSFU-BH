/* SPDX-License-Identifier: Apache-2.0
 * What the player hears on board v21: the engine, the tyres, the wind and
 * whatever else the PC game has a recording of. The rules are an adaptation
 * of Michael Malura's re-nfsu race_sounds.cpp and game_sounds.cpp. See NOTICE.
 * This side decides and writes the desk of voices.h, and mixer.c plays it.
 * Without sounds on the disc, and on board v19, the voices of the other sound
 * chips go on as before. Nothing here changes the race. */
#pragma once

#define SOUND_RAM 0x1b000000u      /* The ARM60 sees all of the sound memory here. */
#define DESK ((volatile Desk *)(SOUND_RAM+SOUND_DESK))
#define REPORT ((const volatile Report *)(SOUND_RAM+SOUND_REPORT))
#define sounds_here() (hub_live() && HUB_DISC->sounds.sectors && SOUNDS->magic==SOUNDS_MAGIC)
/* In HUB->sound: nobody could read this group, so it stays silent. */
#define SOUND_LOST (1u<<31)

static struct {
    int racing, digit;             /* Of the last picture: whether a race was on, and the number of the countdown. */
    int gear, pause;               /* The gear, and the pictures until the clutch closes. */
    int slid, hit, rubbed;         /* The pictures of sliding tyres, those until the next hit can be heard, and the wall. */
    int boosting;
    int knock[3];                  /* The hardest hits since then, as in Drive. */
    int near[SOUND_RIVALS];        /* The cars whose engines are heard, counted from one. */
    int turns;                     /* The speed of the engine, in quarters of a turn per minute. */
} heard;
static unsigned front_mix(void);   /* Of front.h. */

/* ----------------------------------------------------------- the groups -- */

/* The part of the car on display that decides about a group. */
static unsigned sound_part(int part) { return HUB->tune==HUB_OWN?part_level(front_mix(),part):HUB->tune; }
/* What a group should hold for the next race. */
static const HubBank *sound_bank(int group) {
    int n=group;                   /* The first two are the same for every car. */
    if(group==GROUP_ENGINE) n=2+ENGINE_LEVELS*SOUNDS->family[HUB->car]+(int)sound_part(PART_ENGINE);
    if(group==GROUP_TYRES) n=18+2*(HUB->event==ATTACK || HUB->event==DRIFT_COURSE)+(sound_part(PART_TYRES)>1);
    if(group==GROUP_NITROUS) n=22+(sound_part(PART_NITROUS)>1);
    return SOUNDS->bank+n;
}
/* The first of so many groups that is not in memory, or -1. */
static int sounds_lack(int groups) {
    for(int i=0;sounds_here() && i<groups;i++) if((HUB->sound[i]&~SOUND_LOST)!=sound_bank(i)->lba) return i;
    return -1;
}
/* Take a group away from the ARM7. The drive may write over it as soon as the ARM7 has said that it knows. */
static int sound_free(int group) {
    HUB->sound[group]=0;
    return !(DESK->ready>>group&1) && REPORT->frame==DESK->frame;
}
/* Once per race program. The ARM7 plays on while another one starts. */
static void sounds_open(void) {
    recorded=sounds_here();
    if(!recorded) return;
    for(int i=0;i<SOUND_GROUPS;i++) DESK->at[i]=SOUNDS->at[i];
}

/* ------------------------------------------------------- what is heard --- */

/* From -15 on the left to 15 on the right. The ears turn with the camera. */
static unsigned sound_pan(int side) {
    side=bound(facing(side),-15,15);
    return (unsigned)(side<0?16-side:side);
}
/* A sound that plays once. */
static void sound_shot(int group,int sound,int level,int side) {
    if(!recorded) return;
    unsigned n=DESK->shots;
    DESK->shot[n%SOUND_SHOTS]=(unsigned)sound|(unsigned)group<<8|(unsigned)level<<16|sound_pan(side)<<24;
    DESK->shots=n+1;
}
static void sound_tone(int tone) { sound_shot(GROUP_COMMON,tone,204,0); }
static unsigned sound_loop(unsigned pitch,int level,int side) { return pitch|(unsigned)level<<16|sound_pan(side)<<24; }

/* Behind every step of a race. */
static void sounds_step(void) {
    shake_step();
    sparks_step();
    for(int i=0;i<3;i++) {
        if(driver.knock[i]>heard.knock[i]) heard.knock[i]=driver.knock[i];
        driver.knock[i]=0;
    }
}
static void sounds_restart(void) {
    heard.racing=heard.digit=heard.gear=heard.pause=heard.slid=heard.hit=heard.rubbed=heard.boosting=0;
    for(int i=0;i<3;i++) heard.knock[i]=driver.knock[i]=0;
    heard.turns=4*NSFU_IDLE;
}

/* The engine. It turns with the wheels, except that the clutch slips when the car starts to move. The pedals are in Q8. */
static unsigned sound_engine(int gas) {
    int idle=4*NSFU_IDLE, gear=bound(JOB->gear,1,NSFU_GEARS), free=!!driver.countdown, turns, shifts;
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG) turns=4*drag.rpm;
    else
#endif
    {
        turns=(mag(driver.speed)*drive_spin_q5[gear-1]+1024)>>11;
        int least=free || gear==1?idle+(((4*NSFU_REDLINE-idle)*(free?9:6)>>4)*gas>>8):idle;
        if(turns<least) turns=least;
    }
    if(heard.gear && heard.gear!=JOB->gear && !free) {
        heard.pause=5;
        sound_shot(GROUP_ENGINE,SOUND_RELEASE,102,0);
    }
    heard.gear=JOB->gear;
    shifts=heard.pause;
    if(shifts && !--heard.pause) sound_shot(GROUP_ENGINE,SOUND_ENGAGE,102,0);
    /* Without the wheels, the revs take longer to rise and to fall. */
    heard.turns+=(turns-heard.turns)*(free?2:shifts?4:6)>>3;
    /* The chip gets a share of the redline: the ratio is 60/65,536 of it, and 273/65,536 is a part of 240. */
    unsigned share=(((unsigned)bound(heard.turns,0,65535)*NSFU_RPM_RATIO>>8)*273)>>8;
    return (share>65535?65535:share)|(gas && !shifts?(unsigned)(gas-1)<<16:0)|255u<<24;
}
/* The tyres: how fast they slip to the side, and whether power or the brakes take their grip. */
static void sound_tyres(int gas,int brake) {
    static const uint8_t root[17]={0,64,90,111,128,143,156,169,181,192,202,212,222,231,239,247,255};
    /* Sideways speed in Q8 m/s. The angle is small, so its sine is the angle. */
    int side=((driver.speed>>4)*(mag(driver.slip_angle)>>4)*1144)>>16, spin=0;
    side=bound((side-512)*12051>>16,0,256);
    if(gas && !driver.countdown && driver.gear<2 && driver.speed<8*256) spin=(256-(driver.speed>>3))*gas>>8;
    if(brake && driver.speed>10*256) spin=bound((driver.speed-10*256)>>4,0,144)*brake>>8;
    if(driver.speed>5*256 && driver.loose>spin) spin=driver.loose;
    spin=bound(spin,0,256);
    if(side || spin) ++heard.slid;
    else heard.slid=0;
    if(heard.slid<5) side=spin=0;  /* Not for a moment only. */
    DESK->loop[LOOP_SIDE]=sound_loop(15565+(unsigned)(side*6),root[side>>4]*89>>8,0);
    DESK->loop[LOOP_SPIN]=sound_loop(15565+(unsigned)(spin*6),root[spin>>4]*89>>8,0);
}
/* Whatever the car hits, in three strengths, and the wall that it rubs along. */
static void sound_hits(void) {
    static const short least[3]={427,1280,2987}; /* Q8 m/s. */
    int hard=heard.knock[0], car=hard && heard.knock[1]==hard, side=9*driver.contact, strong=-1;
    int rubs=driver.scrape>DRIVE_SCRAPE-9 && driver.speed>3*256;
    while(strong<2 && hard>=least[strong+1]) ++strong;
    if(heard.hit) --heard.hit;
    else if(strong>=(heard.rubbed && !car)) { /* A light touch is part of the rubbing. */
        sound_shot(GROUP_COMMON,(car?SOUND_CAR:SOUND_WALL)+strong,bound(64+(hard*1958>>16),0,166),car?0:side);
        heard.hit=7;
    }
    heard.rubbed=rubs;
    for(int i=0;i<3;i++) heard.knock[i]=0;
    DESK->loop[LOOP_SCRAPE]=sound_loop((unsigned)bound(14746+(driver.speed>>1),0,20000),
                                       rubs?bound(driver.speed*870>>16,0,102):0,side);
}
/* The engines of the two cars that are heard best. */
static void sound_rivals(void) {
    static const uint16_t spin[6]={1750,1077,757,571,452,350}; /* Quarters of a turn per minute at 1 m/s. */
    int loud[SOUND_RIVALS]={0,0}, best[SOUND_RIVALS]={0,0};
    for(int i=0;i<PACK_PLAYER;i++) {
        if(JOB->field[i].speed<0) continue;
        int far=mag(pack_gap(JOB->field[i].distance-driver.distance)), aside=mag(JOB->field[i].lateral-driver.lateral);
        far=far>aside?far+(aside>>1):aside+(far>>1);
        if(far>=60*256) continue;
        int near=256-(far*1092>>16), level=(near*near>>8)*(i<PACK_RIVALS?110:56)>>8;
        if(level<=loud[1]) continue;
        int first=level>loud[0];
        if(first) { loud[1]=loud[0]; best[1]=best[0]; }
        loud[!first]=level;
        best[!first]=i+1;
    }
    if((best[0] && best[0]==heard.near[1]) || (best[1] && best[1]==heard.near[0])) { /* Each keeps its channel. */
        int a=loud[0], b=best[0];
        loud[0]=loud[1]; best[0]=best[1];
        loud[1]=a; best[1]=b;
    }
    for(int k=0;k<SOUND_RIVALS;k++) {
        int i=best[k]-1;
        heard.near[k]=best[k];
        if(i<0) { DESK->rival[k]&=~(255u<<16); continue; }
        unsigned model=JOB->riders?rider(i)->where>>24:0, family=model<HUB_CARS?SOUNDS->family[model]:0;
        int speed=JOB->field[i].speed, gap=pack_gap(JOB->field[i].distance-driver.distance), gear=0;
        while(gear<5 && speed*(int)spin[gear]>>8>26500) ++gear;
        int turns=(speed*(int)(i<PACK_RIVALS?spin[gear]:500)>>8)+(i<PACK_RIVALS?0:2400);
        if(turns<4000) turns=4000;
        /* What comes closer sounds higher. */
        turns+=turns*((gap>0?driver.speed-speed:speed-driver.speed)>>6)*48>>16;
        /* A car beside the player is on one side. Far away it is in the middle, like the street. */
        int across=bound(JOB->field[i].lateral-driver.lateral,-2048,2048), side=(across*10*inverse[bound((mag(gap)+512)>>4,1,2047)])>>20;
        DESK->rival[k]=(unsigned)bound(turns,0,65535)|(unsigned)loud[k]<<16|sound_pan(side)<<24|family<<29;
    }
}
/* Once in every picture, behind everything that it hears about. */
static void sounds_play(void) {
    int racing=JOB->phase==1 || JOB->phase==2, gas=drive_part(&driver,DRIVE_GAS,JOB->keys&1);
    unsigned ready=0;
    if(!recorded) return;
    for(int i=0;i<SOUND_GROUPS;i++) if(HUB->sound[i] && !(HUB->sound[i]&SOUND_LOST)) ready|=1u<<i;
    DESK->ready=ready;
    if(racing) {
        int fast=bound((driver.speed-15*256)*1192>>16,0,256);
        int digit=1+(JOB->countdown>108)+(JOB->countdown>54)+(JOB->countdown>0);
        if(digit>1 && digit!=heard.digit) sound_shot(GROUP_COMMON,TONE_UP,153,0);
        if(digit==1 && heard.digit>1) sound_shot(GROUP_COMMON,TONE_SELECT,178,0);
        heard.digit=digit;
        DESK->engine=sound_engine(gas);
        DESK->loop[LOOP_WIND]=sound_loop(14746+(unsigned)(fast*3277>>8),fast*64>>8,0);
        DESK->loop[LOOP_BURN]=sound_loop(16384,JOB->boosting?102:0,0);
        if(JOB->boosting!=heard.boosting) sound_shot(GROUP_NITROUS,JOB->boosting?SOUND_IGNITE:SOUND_BURNT,128,0);
        heard.boosting=JOB->boosting;
        sound_tyres(gas,drive_part(&driver,DRIVE_STOP,JOB->keys&2));
        sound_hits();
        sound_rivals();
    } else {
#ifdef NSFU_DRAG_COURSE
        if(JOB->phase==5 && drag.status) heard.knock[0]=heard.knock[1]=drag.status==DR_TOTAL?4000:2000;
#endif
        if(heard.racing) sound_hits(); /* A race can end with one. */
        /* In a pause, behind the finish and in the menu everything that goes on falls silent. */
        DESK->engine&=0xffffffu;
        for(int i=0;i<SOUND_RIVALS;i++) DESK->rival[i]&=~(255u<<16);
        for(int i=0;i<SOUND_LOOPS;i++) DESK->loop[i]&=~(255u<<16);
    }
    heard.racing=racing;
    FENCE();
    ++DESK->frame;
}
