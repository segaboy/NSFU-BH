/* SPDX-License-Identifier: Apache-2.0
 * Sparks where the player's car rubs along a wall, and where it hits a wall or another car hard. They fly in the frame of the
 * road beside the car, and foreground.h draws them.
 * When there are any follows the PC game as re-nfsu reads it in engine/fx/car_effects.cpp: along a wall from 15 m/s on and
 * most of them at 50 m/s, and in a hit of 10 to 15 t m/s. Their number, their way and their light are the port's own. */
#pragma once

enum {
    SPARKS=72, SPARK_LIFE=16,             /* So many at once, and for so many pictures at most. */
    SPARK_SLOW=15*256, SPARK_FAST=50*256, /* Along a wall, in Q8 m/s. */
    SPARK_HARD=8*256, SPARK_CRASH=12*256, /* What such a hit takes from a car of 1.25 t. */
    SPARK_SIDE=922,                       /* From the middle of the car to a wall beside it, in Q10 metres. */
    SPARK_RUB=170, SPARK_BURST=290,       /* How fast they leave the car, in Q10 metres a picture: 5 and 8.5 m/s. */
    SPARK_GLOW=16
};
/* To the right of the middle of the car, above the road and ahead in Q10 metres, how far it goes until the next picture, and
 * where the last one had it. */
typedef struct { int x,y,z, vx,vy,vz, left; unsigned seen; } Spark;
static Spark spark[SPARKS];
/* The next place in the list, a part of a spark in Q8, how far the car went in the last picture, and the light where the last
 * ones came from. It fades and flickers. */
static struct { int next, due, pace, glow, light, x,y,z; unsigned seed; } sparks;

static void sparks_restart(void) {
    for(int i=0;i<SPARKS;i++) spark[i].left=0;
    sparks.due=sparks.pace=sparks.glow=sparks.light=0;
    JOB->sparks=0;
}
static int spark_dice(int sides) {
    sparks.seed=1664525u*sparks.seed+1013904223u;
    return (int)((sparks.seed>>16)*(unsigned)sides>>16);
}
/* Some from one place. A wall sends them to the other side, and two cars to both. */
static void sparks_add(int many,int x,int y,int z,int wall,int fast) {
    if(!many) return;
    JOB->sparks+=many;
    while(many--) {
        Spark *s=spark+sparks.next;
        if(++sparks.next==SPARKS) sparks.next=0;
        s->x=x; s->y=y+spark_dice(300); s->z=z;
        s->vx=wall?-wall*spark_dice(fast):spark_dice(2*fast)-fast;
        s->vy=(fast>>2)+spark_dice(fast);
        s->vz=spark_dice(fast)-fast;
        s->left=SPARK_LIFE-spark_dice(6);
        s->seen=0;
    }
    sparks.x=x; sparks.y=y+150; sparks.z=z;
    sparks.glow=SPARK_GLOW;
}
/* Behind every step of a race, before sounds.h forgets the hit. */
static void sparks_step(void) {
    int hard=driver.knock[0], car=hard && driver.knock[1]==hard, side=driver.contact;
    int burst=hard>SPARK_HARD?16+((bound(hard,0,SPARK_CRASH)-SPARK_HARD)*24>>10):0, many=0;
    if(side && driver.scrape>DRIVE_SCRAPE-9 && driver.speed>SPARK_SLOW) {
        sparks.due+=768+((bound(driver.speed,0,SPARK_FAST)-SPARK_SLOW)*7489>>16);
        many=sparks.due>>8;
        sparks.due&=255;
    }
    if(side && (many || (burst && !car))) {
        /* As in drive_rail(), the nose or the tail is at the wall, or all of the side between them. */
        int angle=drive_scale(driver.heading*286,8);
        int corner=bound(drive_scale(angle*side*DRIVE_CORNER,9),-DRIVE_CORNER,DRIVE_CORNER), rest=DRIVE_CORNER-mag(corner);
        int x=side*(SPARK_SIDE+(bound(mag(angle),0,16384)*DRIVE_CORNER>>12)), z=4*(corner-rest+spark_dice(2*rest+1));
        sparks_add(many,x,250,z,side,SPARK_RUB);
        if(!car) sparks_add(burst,x,250,z,side,SPARK_BURST);
    }
    if(burst && car) sparks_add(burst,4*pack_spot[0],400,4*pack_spot[1],0,SPARK_BURST);
}
/* On to the next picture. A spark keeps its own way over the road, so it falls behind a fast car and flies on ahead of one that a
 * wall has stopped. The air takes an eighth of its speed in every picture, and the road half of its fall. */
static void sparks_move(void) {
    int pace=driver.speed*34>>8;
    for(int i=0;i<SPARKS;i++) {
        Spark *s=spark+i;
        if(!s->left || !--s->left) continue;
        int over=s->vz+sparks.pace;
        s->vz=over-(over>>3)-pace;
        s->vx-=s->vx>>3;
        s->vy-=11+(s->vy>>3);
        s->x+=s->vx; s->y+=s->vy; s->z+=s->vz;
        if(s->y<0) { s->y=0; s->vy=-s->vy>>1; }
    }
    sparks.pace=pace;
    sparks.light=sparks.glow-spark_dice(1+(sparks.glow>>1));
    sparks.glow-=(sparks.glow+3)>>2;
}
