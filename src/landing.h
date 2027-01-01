/* SPDX-License-Identifier: Apache-2.0
 * What the player hears, feels and sees when the car comes down on the road, and the end of the ground on the other side of a gap.
 * The rules are the port's own. */
#pragma once
#ifdef NSFU_HUB
enum { LAND_FELT=256, LAND_HARD=6*256, LAND_SPARKS=7*256 }; /* How fast the road stops it, in Q8 m/s. */
/* Behind every step of a race. */
static void landing_step(void) {
    const int hard=jump.thud, motor=bound(40+(hard>>4),0,255);
    jump.thud=0;
    if(hard<LAND_FELT) return;
    if(motor>shake.hit) shake.hit=motor;
    sound_shot(GROUP_COMMON,SOUND_CAR+(hard>LAND_HARD),bound(48+(hard>>4),0,166),0);
    /* Every wheel rubs on the road until it turns as fast as the car moves again. */
    for(int i=0;i<2;i++) smoke_axle(driver.lateral,driver.distance,i?SMOKE_FRONT:SMOKE_REAR,driver.heading*286>>8,bound(60+(hard>>4),0,200),4,0,
                                    driver.speed*34*3>>11);
    if(hard>LAND_SPARKS) sparks_add(bound((hard-LAND_SPARKS)>>5,6,20),0,40,-900,0,SPARK_RUB);
}
#endif
