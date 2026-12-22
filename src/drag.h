/* SPDX-License-Identifier: Apache-2.0
 * ARM60 adaptation of Michael Malura's re-nfsu drag_shift.cpp,
 * drag_race.cpp and vehicle.cpp. See NOTICE and docs/drag.md.
 * One live step per 1/60 s. Lane coordinates and velocities are Q8.
 */
#pragma once
enum { DR_SHORT=1, DR_GOOD, DR_PERFECT, DR_OVER, DR_DOWN, DR_BLOWN, DR_TOTAL };
typedef struct {
    int lane, hold, rpm, grade, flash, shifts, perfect, top, quality;
    int bonus, heat, critical, status, best, winner, lanes, launch, dodges, nitro;
} Drag;
static Drag drag;

static inline int drag_center(int lane) { return lane*896-1344; }
static inline int drag_lane(int x) { return (x>=-896)+(x>=0)+(x>=896); }
static inline int drag_window(int gear,int pro) {
    static const int window[4][6]={{560,360,175,160,140,140},{600,400,230,220,160,160},
                                   {850,550,300,250,200,180},{1100,750,400,325,290,230}};
    int base=window[DRAG_CLASS][bound(gear,0,5)];
    return pro?(3*base)>>1:3*base;
}
static inline int drag_quality(int rpm,int gear,int pro) {
    int diff=40*(rpm-drag_target[gear]), width=drag_window(gear,pro);
    if(diff<=-38*width) return 0;
    if(diff< -19*width) return 50;
    if(diff<=0) return 85;
    return diff<2*width?100:-100;
}
static int drag_wheel_rpm(void) {
    return driver.gear?bound((driver.speed*drive_spin_q5[driver.gear-1]+4096)>>13,
                              NSFU_IDLE,NSFU_REDLINE+1200):drag.rpm;
}
static void drag_shift(int down) {
    int gear=driver.gear;
    if(down) {
        if(!gear) return;
        driver.gear--;
        drag.grade=DR_DOWN;
        drag.bonus=drag.quality=0;
    } else {
        if(gear>=NSFU_GEARS) return;
        int q=drag_quality(drag.rpm,gear,JOB->pro);
        drag.quality=q;
        drag.grade=q>50?DR_PERFECT:q>0?DR_GOOD:q<0?DR_OVER:DR_SHORT;
        ++drag.shifts;
        if(q>50) ++drag.perfect;
        if(!gear && !driver.ticks) drag.launch=drag.grade;
        drag.bonus=30;
        ++driver.gear;
    }
    drag.flash=37;
    drag.rpm=drag_wheel_rpm();
}

// Heat units are 1/1200. +7 and -2 per step give +0.35/s and -0.10/s.
static void drag_temperature(void) {
    int hot=driver.gear && drag.rpm>=NSFU_REDLINE &&
        !(driver.gear==1 && drag.bonus && drag.quality>0);
    drag.heat=bound(drag.heat+(hot?7:-2),0,1200);
    drag.critical=drag.heat>=1140?drag.critical+1:0;
    if(drag.critical>60) drag.status=DR_BLOWN;
}

static void drag_setup(void) {
    drag.lane=3;
    drag.rpm=NSFU_IDLE;
    drag.hold=drag.grade=drag.flash=drag.shifts=drag.perfect=drag.top=drag.quality=0;
    drag.bonus=drag.heat=drag.critical=drag.status=drag.winner=drag.lanes=drag.nitro=0;
    drag.launch=drag.dodges=drag.best=0;
    JOB->laps=1;
#ifdef NSFU_RECORDS
    drag.best=RECORDS->drag_best[JOB->pro!=0];
#endif
    driver.lateral=drag_center(drag.lane);
    driver.place=1;
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=&pack_cars[i];
        c->distance=0;
        c->lateral=c->lane=drag_center(i%4);
        if(i>=PACK_TRAFFIC) {
            c->distance=(500+325*(i-PACK_TRAFFIC))*256;
            c->speed=(14+(i-PACK_TRAFFIC)*2)*256;
            c->lateral=c->lane=drag_center(i==3?1:i==4?2:3);
        }
    }
    pack_publish();
}

static int drag_block(int distance,int lane,int ahead) {
    for(int j=0;j<2;j++) {
        const int *z=drag_closures[j];
        if(distance+ahead>=z[0]*256 && distance<z[1]*256 && (z[2]&(1<<lane)))
            return 1;
    }
    return 0;
}
static int drag_room(int id,int lane) {
    PackCar *c=pack_cars+id;
    int best=drag_block(c->distance,lane,170*256)?0:240*256;
    for(int j=0;j<=PACK_PLAYER;j++) if(id!=j) {
        int dx=(j==PACK_PLAYER?driver.lateral:pack_cars[j].lateral)-drag_center(lane);
        int dz=(j==PACK_PLAYER?driver.distance:pack_cars[j].distance)-c->distance;
        if(mag(dx)<600 && dz>-8*256 && dz<best) best=dz;
    }
    return best;
}
static void drag_rivals(void) {
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        if(c->done) continue;
        if(i<PACK_RIVALS) {
            // Each opponent chooses a clear adjacent lane at 10 Hz.
            if(!c->cooldown) {
                int lane=drag_lane(c->lane), best=drag_room(i,lane), pick=lane;
                if(best<2*c->speed && c->speed>8*256) {
                    for(int side=-1;side<=1;side+=2) {
                        int next=lane+side;
                        if((unsigned)next>=4) continue;
                        int gap=drag_room(i,next);
                        if(gap>best+8*256) {best=gap; pick=next;}
                    }
                }
                c->lane=drag_center(pick);
                c->goal=(best*5<6*c->speed && c->speed>15*256)?10*256:(68-i+3*JOB->pro)*256;
                c->cooldown=6;
            }
            --c->cooldown;
            // Speed-dependent thrust, a short second-gear push and top end.
            int push=bound(36-((c->speed*31)>>14)-2*i+JOB->pro*3,5,42);
            if(c->speed>20*256 && c->speed<32*256) push+=2+i;
            c->speed=bound(c->speed+bound(c->goal-c->speed,-50,push),0,78*256);
            c->side=bound((c->lane-c->lateral)*5,-6*256,6*256);
            c->lateral+=drive_integral(c->side,&c->side_rem);
        }
        c->distance+=drive_integral(c->speed,&c->forward_rem);
        if(c->distance>=LENGTH) {
            c->done=1;
            if(i<3 && !drag.winner) drag.winner=driver.ticks;
        }
    }
}

static void drag_lane_input(int turn) {
    if(!turn || driver.speed<2*256) { drag.hold=0; return; }
    if(turn*drag.hold<=0) drag.hold=0;
    // Tap for one lane. Repeat a held direction after 400 ms.
    if(!drag.hold || mag(drag.hold)>=24) {
        int lane=bound(drag.lane+turn,0,3);
        if(lane!=drag.lane) ++drag.lanes;
        drag.lane=lane;
        drag.hold=0;
    }
    drag.hold+=turn;
}
static void drag_player(int gas,int brake,int turn,int boost) {
    int prev=driver.distance;
    drag_lane_input(turn);
    int want=bound(6*(drag_center(drag.lane)-driver.lateral),-7*256,7*256);
    driver.side_speed+=bound(want-driver.side_speed,-118,118);
    driver.lateral+=drive_integral(driver.side_speed,&driver.side_rem);
    driver.steer=driver.side_speed*2;
    driver.heading=driver.steer-(driver.steer>>3);
    driver.roll=-(driver.side_speed>>2);
    int force=driver.gear?drive_force(&driver,gas,boost):0;
    if(drag.bonus) {
        if(drag.quality>0) force+=force*drag.quality*drag.bonus/1500;
        else if(drag.quality<0 && driver.gear>1) force=force*35/100;
        --drag.bonus;
    }
    if(boost && ++drag.nitro<=30) force+=force>>1;
    if(!boost) drag.nitro=0;
    if(drag.heat>840) force=force*(1200-drag.heat)/396;
    int limit=boost && drag.nitro<=30?15*256:12*256;
    int resist=(((driver.speed*driver.speed)>>12)*NSFU_DRAG_Q20)>>16;
    if(brake) resist+=12*256;
    else if(!gas) resist+=256;
    driver.speed=bound(driver.speed+drive_integral(bound(force,0,limit)-resist,&driver.speed_rem),0,96*256);
    driver.distance+=drive_integral(driver.speed,&driver.distance_rem);
    drag.rpm=driver.gear?drag_wheel_rpm():bound(drag.rpm+(gas?145:-100),NSFU_IDLE,NSFU_REDLINE);
    drag_temperature();
    int kmh=drive_kmh(&driver);
    if(kmh>drag.top) drag.top=kmh;
    for(int j=0;j<2;j++) {
        const int *z=drag_closures[j];
        if(driver.distance>=z[0]*256 && driver.distance<z[1]*256 &&
           (z[2]&(1<<drag_lane(driver.lateral)))) drag.status=DR_TOTAL;
        if(prev<z[1]*256 && driver.distance>=z[1]*256) ++drag.dodges;
    }
    drive_score(&driver,prev,LENGTH,1,-1);
}

static void drag_contact(void) {
    PackCar *p=pack_cars+PACK_PLAYER;
    p->distance=driver.distance; p->lateral=driver.lateral;
    p->speed=driver.speed; p->side=driver.side_speed;
    int barrier=drag.status==DR_TOTAL;
    unsigned active=0;
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        if(c->done || mag(c->distance-p->distance)>=1088 || mag(c->lateral-p->lateral)>=448) continue;
        if(mag(p->speed-c->speed)>=35*256) drag.status=DR_TOTAL;
        pack_hit(i,PACK_PLAYER,&active);
    }
    pack_touch=active;
    driver.speed=bound(p->speed,0,96*256);
    driver.lateral=bound(p->lateral,-1500,1500);
    driver.side_speed=p->side;
    driver.place=1;
    for(int i=0;i<3;i++) if(pack_cars[i].distance>driver.distance || pack_cars[i].done) ++driver.place;
    if(drag.status) {
        driver.finish=2;
        driver.place=4;
        if(barrier) { ++driver.hits; ++JOB->collisions; }
        if(drag.status==DR_TOTAL) driver.speed=0;
    } else if(driver.lap) {
        driver.finish=driver.place==1?1:2;
        if(!drag.best || driver.ticks<drag.best) {
            drag.best=driver.ticks; new_record=1;
#ifdef NSFU_RECORDS
            RECORDS->drag_best[JOB->pro!=0]=drag.best;
#endif
        }
    }
}

// Once per displayed frame. A new press shifts at the start of that frame.
static void drag_frame(int down,int gas,int brake,int turn) {
    if(!driver.countdown && (down&512)) drag_shift(brake);
    for(int i=0;i<FRAME_STEPS && !driver.finish;i++) {
        if(driver.countdown) {
            drag.rpm=bound(drag.rpm+(gas?145:-100),NSFU_IDLE,NSFU_REDLINE);
            if(!--driver.countdown) drag_shift(0);
            continue;
        }
        ++driver.ticks;
        if(drag.flash) --drag.flash;
        drag_rivals();
        drag_player(gas,brake,turn,JOB->boosting);
        drag_contact();
    }
    pack_publish();
}
