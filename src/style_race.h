/* SPDX-License-Identifier: Apache-2.0
 * What the rules of style.h see of a race. The disc of hub.py has their
 * table. Nothing here changes the race, so it is the same without points. */
#pragma once
#define STYLE ((const StyleTable *)HUB_STYLE)
#define style_here() (hub_live() && STYLE->magic==STYLE_MAGIC)

static Style style;
static int style_booked;                 /* The points of this race are on the player's account. */
static int style_page;                   /* They have a page of their own behind the results. */

static void style_restart(void) {
    int kind=mode==DRAG?STYLE_DRAG:solo?STYLE_DRIFT:mode==SPRINT?STYLE_SPRINT:STYLE_CIRCUIT;
    style_reset(&style,style_here() && !lineup.free?STYLE->item:0,kind); /* A free run has no end that could book them. */
    style_booked=style_page=0;
}
/* Behind everything else in a step. nitro is the player's key for the nitrous. */
static void style_step(int live,int nitro) {
    StyleStep f;
    int lost=0;
    if(!style.item) return;
    f.live=live;
    f.purge=nitro && !solo;              /* Before the start it only blows off. */
    f.speed=driver.speed;
    f.side=driver.side_speed;
    f.slip=driver.slip_angle;
    f.time=driver.ticks;
    /* A Drift Attack has no winner, although others are on the road. */
    f.place=attack?0:driver.place;
    f.racers=attack?1:1+lineup.rivals;
    f.gate=driver.max_checkpoint;
    f.lap=driver.lap;
    f.hit=driver.knock[0];
    f.car_hit=driver.knock[1];
    f.traffic_hit=driver.knock[2];
    f.back=driver.cooldown==120;
    f.air=0;
#ifdef COURSE_JUMPS
    if(driver.aloft) f.air=player_flight.air;
#endif
    f.valid=f.gaining=f.chain=f.cars=0;
#ifdef NSFU_DRIFT_COURSE
    f.valid=slide.valid;
    f.gaining=slide.gaining;
    f.chain=slide.chain;
#else
    f.cars=STYLE_CARS;
    for(int i=0;i<STYLE_CARS;i++) {
        const PackCar *c=pack_cars+i;
        /* Who is not on the road is far away. */
        f.car[i].ahead=pack_absent(i) || c->done?1<<20:pack_gap(c->distance-driver.distance);
        f.car[i].across=c->lateral-driver.lateral;
        f.car[i].speed=c->speed;
        f.car[i].side=c->side;
    }
#endif
#ifdef NSFU_DRAG_COURSE
    if(drag.status) lost=drag.status==DR_BLOWN?STYLE_ENGINE:STYLE_WRECK;
#endif
    if(driver.finish) style_finish(&style,&f,JOB->laps,lineup.limit,lost);
    else style_update(&style,&f);
}
