/* SPDX-License-Identifier: Apache-2.0
 * The ARM60's four-car field. Route-relative adaptation of Michael Malura's
 * re-nfsu AiDriver::avoid_obstacles, corner_speed and Race::rank. See NOTICE.
 * All positions in Q8 metres and velocities in Q8 metres per second.
 */
#pragma once

enum { PACK_RIVALS=3, PACK_TRAFFIC=3, PACK_PLAYER=4 };
typedef struct {
    int distance, lateral, speed, side, forward_rem, side_rem;
    int goal, lane, accel, bias, defend, cooldown, done;
} PackCar;

static PackCar pack_cars[5];
static unsigned pack_seed, pack_touch, pack_behind;

static unsigned pack_random(void) {
    pack_seed=1664525u*pack_seed+1013904223u;
    return pack_seed>>16;
}
static int pack_edge(int sector) {
    return bound(((course[sector].width-90)*655)>>8,320,5632);
}
static void pack_publish(void) {
    int lead=0;
    for(int i=0;i<4;++i) {
        PackCar *c=pack_cars+i;
        JOB->field[i].distance=c->distance;
        JOB->field[i].lateral=c->lateral;
        JOB->field[i].speed=c->speed;
        // 57.3 degrees per radian, reduced gain at high speed.
        int gain=bound(6-(c->speed>>11),1,5);
        JOB->field[i].yaw=bound(c->side*gain,-24*256,24*256);
        if(i<PACK_RIVALS && c->distance>pack_cars[lead].distance) lead=i;
    }
    JOB->opponent=pack_cars[lead].distance;
    JOB->rival_lane=pack_cars[lead].lateral;
    JOB->traffic=pack_cars[PACK_TRAFFIC].distance;
}
static void pack_start(void) {
    static const int grid[4]={-624,650,48,-784};
    pack_seed=COURSE_COUNT*3541u+COURSE_SPLIT1_Q24;
    pack_touch=pack_behind=0;
    for(int i=0;i<5;++i) {
        PackCar *c=pack_cars+i;
        // Explicit scalar stores on the freestanding ARM.
        c->distance=c->lateral=c->speed=c->side=c->forward_rem=c->side_rem=0;
        c->goal=c->lane=c->accel=c->bias=c->defend=c->cooldown=c->done=0;
        if(i==PACK_PLAYER) break;
        c->distance=(i==PACK_TRAFFIC?140:6+5*i)*256;
        int edge=pack_edge(section(c->distance));
        c->lateral=c->lane=bound(grid[i],-edge,edge);
        c->accel=37-2*i+(int)(pack_random()&1);
        c->bias=(int)(pack_random()&63)-32+(2-i)*80;
    }
    JOB->passes=JOB->blocks=JOB->contacts=JOB->bumps=0;
    JOB->collisions=0;
    driver.place=4;
    pack_publish();
}

// Sample the apex and setup for the next turn, then test the lane against
// closing traffic. Replan at the controller cadence and integrate at 60 Hz.
static void pack_plan(void) {
    int pro=JOB->pro;
    PackCar *t=pack_cars+PACK_TRAFFIC;
    int turn=course[section(t->distance+24*256)].bend;
    t->goal=(18-(int)w.pace)*256;
    t->lane=(t->lane>0?1:-1)*(1190-(int)w.avoidance*52)+bound(turn*3,-420,420);
    for(int i=0;i<PACK_RIVALS;i++) {
        PackCar *c=pack_cars+i;
        int k=section(c->distance), next=section(c->distance+16*256);
        int outer=section(c->distance+48*256);
        int edge=bound(pack_edge(next),320,bound(pack_edge(k),320,1420));
        int apex=bound((course[k].bend+course[next].bend)*4-course[outer].bend*3,-760,760);
        int bias=(int)w.lane*52-182;
        int goal=drive_ai_plan(c->speed,k,pro)+c->bias+((int)w.rival-(int)w.turn)*71;
        // Smoothly close the gap if the SMS worker requests pursuit.
        // Keep the brake horizon and acceleration limits active. Neither
        // speed nor progress is copied directly from the player.
        int lag=driver.distance-c->distance-(8+3*i)*256;
        if(pro) goal+=510;
        if(lag>0 && w.rival) {
            int allowance=bound(lag,0,((int)w.rival*12)*256);
            int target=driver.speed+bound(lag>>2,0,9*256);
            goal+=bound(target-goal,0,bound(allowance,0,goal));
        }
        // Distinct launch lines keep the staggered grid open until moving.
        int lane=c->distance<42*256?c->lane:apex+(i-1)*352+(i==1?-bias:bias);
        lane=bound(lane,-edge,edge);
        int ahead=-1, gap=64*256, behind=-1, rear=18*256;
        for(int j=0;j<5;j++) if(j!=i) {
            PackCar *o=pack_cars+j;
            int ds=o->distance-c->distance, closing=c->speed-o->speed;
            if(ds<0 && -ds<rear && -ds>5*256 && closing<-256 && j!=PACK_TRAFFIC) {
                behind=j; rear=-ds;
            }
            if(ds>=-4*256 && ds<gap && ds<7*256+bound(closing*2,0,48*256) &&
               (mag(o->lateral-lane)<600 || (mag(o->lateral-c->lateral)<580 && ds>0))) {
                ahead=j; gap=ds;
            }
        }
        if(c->cooldown) --c->cooldown;
        if(ahead>=0) {
            PackCar *o=pack_cars+ahead;
            // Try both sides. Reject occupied space and keep the chosen
            // side while alongside rather than touching wheels.
            int best=100000, choice=0;
            for(int side=-1;side<=1;side+=2) {
                int target=o->lateral+side*740;
                if(mag(target)>edge) continue;
                int cost=mag(target-c->lateral)+mag(target-c->lane);
                for(int j=0;j<5;j++) if(j!=i && j!=ahead) {
                    PackCar *p=pack_cars+j;
                    if(mag(p->distance-c->distance)<12*256 &&
                       mag(p->lateral-target)<550) cost+=100000;
                }
                if(cost<best) {best=cost; choice=target;}
            }
            if(best<100000) lane=choice;
            else if(gap>=0 && mag(o->lateral-c->lateral)<530) {
                int cap=o->speed+bound((gap-7*256)>>1,-4*256,24*256);
                if(goal>cap) goal=cap;
                lane=c->lateral;
            }
            c->defend=0;
        } else if(c->defend) {
            --c->defend;
            lane=c->lane;
        } else if(behind>=0 && !c->cooldown && c->speed>9*256) {
            // Hold a defensive move for 0.6 s. Wait two seconds between attempts.
            int cover=bound(pack_cars[behind].lateral,-edge,edge);
            int move=bound(cover-c->lateral,-500,500);
            if(mag(move)>150 && (pro || i!=2)) {
                lane=c->lateral+move;
                c->defend=9; c->cooldown=32;
                ++JOB->blocks;
            }
        }
        c->lane=bound(lane,-edge,edge);
        c->goal=bound(goal,3*256,pro?81*256:75*256);
    }
}

static void pack_step(void) {
    int pro=JOB->pro;
    for(int i=0;i<4;i++) {
        PackCar *c=pack_cars+i;
        int diff=c->goal-c->speed;
        int accel=i==PACK_TRAFFIC?16:c->accel+(pro?8:0);
        if(diff>0) c->speed+=bound((17*diff+256)>>9,1,accel);
        else if(diff<-128) c->speed-=bound((13*(-diff)+128)>>8,1,pro?73:43);
        else if(diff<0) --c->speed;
        c->distance+=drive_integral(c->speed,&c->forward_rem);
        int side=bound(c->speed>>2,0,i==PACK_TRAFFIC?360:1152);
        int desired=bound((c->lane-c->lateral)*2,-side,side);
        c->side+=bound(desired-c->side,-42,42);
        c->lateral+=drive_integral(c->side,&c->side_rem);
        int edge=pack_edge(section(c->distance));
        if(mag(c->lateral)>edge) {
            c->lateral=c->lateral<0?-edge:edge;
            c->side=c->side_rem=0;
        }
    }
}

// Axis-aligned contact in the lane frame. Split the impulse between
// both cars and separate the overlap. A persistent pair counts once.
static void pack_hit(int i,int j,unsigned *active) {
    PackCar *a=pack_cars+i,*b=pack_cars+j;
    int dz=b->distance-a->distance;
    if(mag(dz)>1180 || a->done || b->done) return;
    int dx=b->lateral-a->lateral;
    if(mag(dx)>510) return;
    unsigned key=1u<<(i*5+j);
    int longitudinal=1088-mag(dz),side=448-mag(dx);
    if(longitudinal<=0 || side<=0) {
        *active|=pack_touch&key;
        return;
    }
    *active|=key;
    if(!(pack_touch&key)) {
        if(j==PACK_PLAYER) {
            ++driver.hits; ++JOB->collisions;
            if(i<PACK_RIVALS) ++JOB->contacts;
        } else ++JOB->bumps;
    }
    if(longitudinal<side) {
        int sign=dz<0?-1:1;
        int relative=(a->speed-b->speed)*sign;
        if(relative>0) {
            int impulse=((relative*151+128)>>8)*sign;
            a->speed-=impulse; b->speed+=impulse;
            if(a->speed<0) a->speed=0;
            // Off-centre bumper strikes displace the lighter traffic car.
            if(i==PACK_TRAFFIC) {
                int kick=bound((dx*relative)>>10,-1750,1750);
                a->side-=kick;
                b->side+=kick>>2;
            }
        }
        // Keep player checkpoint crossings controlled by drive_step.
        int share=j==PACK_PLAYER?0:longitudinal>>1;
        a->distance-=(longitudinal-share)*sign;
        b->distance+=share*sign;
    } else {
        int sign=dx<0?-1:1;
        int relative=(a->side-b->side)*sign;
        if(relative>0) {
            int impulse=((relative*151+128)>>8)*sign;
            a->side-=impulse; b->side+=impulse;
            // Tangential friction on a scrape.
            int drag=bound((a->speed-b->speed)>>3,-(relative>>2),relative>>2);
            a->speed-=drag; b->speed+=drag;
        }
        a->lateral-=(side-(side>>1))*sign;
        b->lateral+=(side>>1)*sign;
    }
}

static void pack_rank(void) {
    if(!driver.ticks) return;
    PackCar *p=pack_cars+PACK_PLAYER;
    p->distance=driver.distance; p->lateral=driver.lateral;
    p->speed=driver.speed; p->side=driver.side_speed;
    unsigned active=0;
    for(int i=0;i<4;i++)
        for(int j=i+1;j<(driver.cooldown>105?4:5);j++) pack_hit(i,j,&active);
    pack_touch=active;
    driver.pitch_rate+=bound((p->speed-driver.speed)>>2,-96,96);
    driver.roll_rate-=bound((p->side-driver.side_speed)>>2,-96,96);
    driver.speed=p->speed;
    driver.side_speed=p->side;
    driver.lateral=p->lateral;
    if(active) {
        for(int i=0;i<4;i++) {
            PackCar *c=pack_cars+i;
            int edge=pack_edge(section(c->distance));
            c->lateral=bound(c->lateral,-edge,edge);
            c->speed=bound(c->speed,0,96*256);
        }
        int wall=pack_edge(section(driver.distance));
        driver.lateral=bound(driver.lateral,-wall,wall);
    }

    int place=1,finished=0,laps=JOB->laps;
    unsigned behind=0;
    for(int i=0;i<PACK_RIVALS;i++) {
        PackCar *c=pack_cars+i;
        if(c->done || c->distance>driver.distance) ++place;
        if(c->distance>=LENGTH*laps) c->done=1;
        finished+=c->done;
        for(int j=0;j<PACK_RIVALS;j++) if(i!=j) {
            unsigned bit=1u<<(i*3+j);
            int gap=c->distance-pack_cars[j].distance;
            if(gap<-4*256 || ((pack_behind&bit) && gap<4*256)) behind|=bit;
            if((pack_behind&bit) && gap>=4*256 && !c->done) ++JOB->passes;
        }
    }
    pack_behind=behind;
    driver.place=place;
    if(driver.lap>=laps) driver.finish=place==1?1:2;
    else if(finished==3) { driver.place=4; driver.finish=2; }

    PackCar *t=pack_cars+PACK_TRAFFIC;
    if(driver.distance-t->distance>40*256) {
        t->distance=driver.distance+(340+(int)(pack_random()&127))*256;
        // Advance only to empty road. Each conflict permanently clears
        // one rival, including when the rivals are in an arbitrary order.
        for(int i=0;i<PACK_RIVALS;i++)
            if(mag(t->distance-pack_cars[i].distance)<10*256) {
                t->distance+=24*256;
                i=-1;
            }
        int edge=bound(pack_edge(section(t->distance)),320,860);
        t->lateral=t->lane=(pack_random()&1)?edge:-edge;
        t->speed=15*256; t->side=t->side_rem=t->forward_rem=0;
    }
}
