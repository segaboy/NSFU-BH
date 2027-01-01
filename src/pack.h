/* SPDX-License-Identifier: Apache-2.0
 * The ARM60's four-car field. Route-relative adaptation of Michael Malura's
 * re-nfsu AiDriver::avoid_obstacles, corner_speed and Race::rank. See NOTICE.
 * All positions in Q8 metres and velocities in Q8 metres per second.
 */
#pragma once
#include "lineup.h"
#include "flight.h"

enum { PACK_RIVALS=3, PACK_TRAFFIC=3, PACK_PLAYER=6 };
typedef struct {
    int distance, lateral, speed, side, forward_rem, side_rem;
    int goal, lane, accel, bias, defend, cooldown, done;
} PackCar;

static PackCar pack_cars[PACK_PLAYER+1];
static unsigned pack_seed, pack_touch, pack_behind;
static int pack_spin; // Turn that contacts of one step give the player.

static unsigned pack_random(void) {
    pack_seed=1664525u*pack_seed+1013904223u;
    return pack_seed>>16;
}
static int pack_edge(int sector) {
    return bound(((course[sector].width-90)*655)>>8,320,5632);
}
// Arc-length comparisons use the shortest gap around the whole course.
// Standings, pursuit and checkpoints still use signed, unwrapped progress.
static inline int pack_gap(int delta) {
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG) return delta;
#endif
    while(delta>LOOP/2) delta-=LOOP;
    while(delta<-(LOOP/2)) delta+=LOOP;
    return delta;
}
/* A car that does not take part. */
static int pack_absent(int i) {
    return i<PACK_RIVALS?i>=lineup.rivals:i-PACK_TRAFFIC>=lineup.civilians;
}
/* A negative speed suppresses the draw on both video processors without
 * changing the bus layout. */
static void pack_hide(int i) {
    JOB->field[i].speed=-1;
    JOB->field[i].distance=driver.distance;
    JOB->field[i].lateral=1<<15;
    JOB->field[i].yaw=0;
}
/* The place of the next rival at the finish line. */
static int pack_home(void) {
    int place=1;
    for(int i=0;i<lineup.rivals;i++) place+=!!pack_cars[i].done;
    return place;
}
static void pack_publish(void) {
    int lead=0;
#ifdef NSFU_DRIFT
    if(elimination) while(lead<PACK_RIVALS-1 && knockout.out[lead]) ++lead;
#endif
    for(int i=0;i<PACK_PLAYER;++i) {
        PackCar *c=pack_cars+i;
        if(pack_absent(i)) {
            pack_hide(i);
            continue;
        }
        JOB->field[i].distance=c->distance;
        JOB->field[i].lateral=c->lateral;
        JOB->field[i].speed=c->speed;
#ifdef NSFU_DRIFT
        // Racing opponents never reverse, so a negative speed can hide them.
#ifdef NSFU_DRAG_COURSE
        if(c->distance>=RUNOUT) JOB->field[i].speed=-1;
#endif
        if(solo || (elimination && i<PACK_RIVALS && !ko_visible(&knockout,i)))
            JOB->field[i].speed=-1;
        if(elimination && i<PACK_RIVALS && knockout.out[i]) {
            JOB->field[i].yaw=0;
            continue;
        }
#endif
        // 57.3 degrees per radian, reduced gain at high speed.
        int gain=bound(6-(c->speed>>11),1,5);
        JOB->field[i].yaw=bound(c->side*gain,-24*256,24*256);
        if(i<PACK_RIVALS && c->distance>pack_cars[lead].distance) lead=i;
    }
    JOB->opponent=pack_cars[lead].distance;
    JOB->rival_lane=pack_cars[lead].lateral;
    // Give the original single-object traffic sensor the next civilian.
    int nearest=LOOP;
    for(int i=PACK_TRAFFIC;i<PACK_TRAFFIC+lineup.civilians;++i) {
        int gap=pack_gap(pack_cars[i].distance-driver.distance);
#ifdef NSFU_DRAG_COURSE
        if(mode==DRAG && (gap<0 || pack_cars[i].done)) continue;
#endif
        if(gap<0) gap+=LOOP;
        if(gap<nearest) nearest=gap;
    }
    JOB->traffic=driver.distance+nearest;
    // Out of sight.
#ifdef NSFU_DRIFT
    if(solo || !lineup.rivals) JOB->opponent=driver.distance-300*256;
    if(solo || !lineup.civilians) JOB->traffic=driver.distance+300*256;
#endif
}
// Rivals drive cars of the player's class. Sample its pull at full throttle,
// less the air, in Q8 m/s per 60 Hz step and for every 8 m/s.
static int pack_pull[11];
static void pack_class(void) {
    for(int i=0;i<=10;i++) {
        driver.speed=i*8*256;
        int force=drive_force(&driver,1,0)-drive_air(driver.speed);
        pack_pull[i]=bound((force*1093)>>16,0,52);
    }
    driver.speed=0;
}
static void pack_start(void) {
    static const int grid[PACK_PLAYER]={-624,650,48,-784,904,-946};
    static const int start_m[PACK_PLAYER]={6,11,16,140,174,210};
    pack_seed=COURSE_COUNT*3541u+COURSE_SPLIT1_Q24;
    pack_touch=pack_behind=0;
    pack_class();
    for(int i=0;i<=PACK_PLAYER;++i) {
        PackCar *c=pack_cars+i;
        // Explicit scalar stores on the freestanding ARM.
        c->distance=c->lateral=c->speed=c->side=c->forward_rem=c->side_rem=0;
        c->goal=c->lane=c->accel=c->bias=c->defend=c->cooldown=c->done=0;
        if(i==PACK_PLAYER) break;
        if(pack_absent(i)) {
            c->done=1;
            continue;
        }
        c->distance=start_m[i]*256;
        int edge=pack_edge(section(c->distance));
        c->lateral=c->lane=bound(grid[i],-edge,edge);
        if(i>=PACK_TRAFFIC) {
            c->bias=grid[i]>0?1:-1;
            c->cooldown=174-28*(i-PACK_TRAFFIC);
            c->accel=16+2*(i-PACK_TRAFFIC);
            continue;
        }
        // Small differences between three cars of one class.
        c->accel=(int)(pack_random()&1)-2*i;
        c->bias=(int)(pack_random()&63)-32+(2-i)*80;
    }
    JOB->passes=JOB->blocks=JOB->contacts=JOB->bumps=0;
    JOB->collisions=0;
    driver.place=1+lineup.rivals;
#ifdef NSFU_DRIFT
    if(solo) driver.place=1;
#endif
    pack_publish();
}

// Civilian drivers follow their own cruise target and merge only when
// the whole path through the centre lane is clear. They slow down when
// approaching traffic already in the lane, including a stopped player.
static void pack_civilian(int i) {
    static const int cruise[3]={18,14,23};
    PackCar *t=pack_cars+i;
    int turn=course[section(t->distance+24*256)].bend;
    int edge=bound(pack_edge(section(t->distance)),320,1190-(int)w.avoidance*52);
    int target=(cruise[i-PACK_TRAFFIC]-(int)w.pace)*256;
    int clear=1, cap=target;
    for(int j=0;j<=PACK_PLAYER;j++) if(i!=j && !pack_cars[j].done) {
        PackCar *other=pack_cars+j;
        int gap=pack_gap(other->distance-t->distance);
        int closing=t->speed-other->speed;
        if(gap>=0) {
            if(gap<12*256+bound(closing*3,0,90*256)) clear=0;
            if(mag(other->lateral-t->lateral)<580 && gap<10*256+bound(closing*2,0,56*256)) {
                int speed=other->speed+((gap-8*256)>>1);
                if(speed<cap) cap=bound(speed,0,target);
            }
        } else if(-gap<10*256+bound(-closing*4,0,180*256)) clear=0;
    }
    if(driver.ticks && t->cooldown) --t->cooldown;
    if(!t->cooldown && t->speed>6*256 && edge>600 && mag(turn)<50 && clear) {
        t->bias=-t->bias;
        t->cooldown=150+(int)(pack_random()&63);
    }
#ifdef COURSE_JUMPS
    // A ramp is for the racers. The others stop in front of it.
    int ramp=jumps_ahead(t->distance)-10*256;
    if(ramp<90*256 && cap>ramp>>1) cap=bound(ramp>>1,0,cap);
#endif
    t->lane=bound(t->bias*edge+bound(turn*3,-420,420),-edge,edge);
    t->goal=cap;
}

// Sample the apex and setup for the next turn, then test the lane against
// closing traffic. Replan at the controller cadence and integrate at 60 Hz.
static void pack_plan(void) {
#ifdef NSFU_DRIFT
    if(solo) return;
#endif
    for(int i=PACK_TRAFFIC;i<PACK_TRAFFIC+lineup.civilians;i++) pack_civilian(i);
    for(int i=0;i<lineup.rivals;i++) {
        PackCar *c=pack_cars+i;
        int skill=lineup.skill[i];
#ifdef NSFU_DRIFT
        if(elimination && c->done) continue;
#endif
        int k=section(c->distance), next=section(c->distance+16*256);
        int outer=section(c->distance+48*256);
        int edge=bound(pack_edge(next),320,bound(pack_edge(k),320,1420));
        int apex=bound((course[k].bend+course[next].bend)*4-course[outer].bend*3,-760,760);
        int bias=(int)w.lane*52-182;
        int goal=rival_plan(c->speed,k,skill)+c->bias+((int)w.rival-(int)w.turn)*71;
        // Smoothly close the gap if the SMS worker requests pursuit.
        // Keep the brake horizon and acceleration limits active. Neither
        // speed nor progress is copied directly from the player.
        int lag=driver.distance-c->distance-(8+3*i)*256;
        if(lag>0 && w.rival) {
            int allowance=(bound(lag,0,((int)w.rival*12)*256)*lineup.band)>>8;
            int target=driver.speed+bound(lag>>2,0,9*256);
            goal+=bound(target-goal,0,bound(allowance,0,goal));
        }
        // Distinct launch lines keep the staggered grid open until moving.
        int lane=c->distance<42*256?c->lane:apex+(i-1)*352+(i==1?-bias:bias);
        lane=bound(lane,-edge,edge);
        int ahead=-1, gap=64*256, behind=-1, rear=18*256;
        for(int j=0;j<=PACK_PLAYER;j++) if(j!=i && !pack_cars[j].done) {
            PackCar *o=pack_cars+j;
            int ds=pack_gap(o->distance-c->distance), closing=c->speed-o->speed;
            if(ds<0 && -ds<rear && -ds>5*256 && closing<-256 && (j<PACK_RIVALS || j==PACK_PLAYER)) {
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
                for(int j=0;j<=PACK_PLAYER;j++) if(j!=i && j!=ahead && !pack_cars[j].done) {
                    PackCar *p=pack_cars+j;
                    if(mag(pack_gap(p->distance-c->distance))<12*256 &&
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
            if(mag(move)>150 && (skill>=SKILL_PRO/2 || i!=2)) {
                lane=c->lateral+move;
                c->defend=9; c->cooldown=32;
                ++JOB->blocks;
            }
        }
        c->lane=bound(lane,-edge,edge);
        c->goal=bound(goal,3*256,rival_blend(75*256,81*256,skill));
#ifdef COURSE_FINISH
        if(c->done) c->goal=0; // Roll out behind the finish line.
#endif
    }
}

static void pack_step(void) {
#ifdef NSFU_DRIFT
    if(solo) return;
#endif
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        if(pack_absent(i)) continue;
#ifdef NSFU_DRIFT
        if(elimination && c->done) continue;
#endif
#ifdef COURSE_HILLS
        Flight *fly=flights+i;
        if(fly->state==FLY_AIR) { // Nothing to push against.
            c->distance+=drive_integral(c->speed,&c->forward_rem);
            c->lateral+=drive_integral(c->side,&c->side_rem);
            fly_step(fly,c->distance,c->speed);
            continue;
        }
#endif
        int diff=c->goal-c->speed;
        int accel=c->accel;
        int stop=rival_blend(43,RIVAL_PRO_STOP,i<PACK_RIVALS?lineup.skill[i]:JOB->pro?SKILL_PRO:SKILL_CLUB);
        if(i<PACK_RIVALS) accel=bound(accel+drive_lookup(pack_pull,10,c->speed>>3),1,52);
#ifdef COURSE_HILLS
        if(i<PACK_RIVALS) accel-=(fly_slope(c->distance)*107+1024)>>11; // 9.81/800/60 m/s for each centimetre.
        if(diff>0) { const int push=bound((17*diff+256)>>9,1,52); c->speed+=push<accel?push:accel; }
#else
        if(diff>0) c->speed+=bound((17*diff+256)>>9,1,accel);
#endif
        else if(diff<-128) c->speed-=bound((13*(-diff)+128)>>8,1,stop);
        else if(diff<0) --c->speed;
        c->distance+=drive_integral(c->speed,&c->forward_rem);
        int side=bound(c->speed>>2,0,i>=PACK_TRAFFIC?420:1152);
        int desired=bound((c->lane-c->lateral)*2,-side,side);
        c->side+=bound(desired-c->side,-42,42);
        c->lateral+=drive_integral(c->side,&c->side_rem);
        int edge=pack_edge(section(c->distance));
        if(mag(c->lateral)>edge) {
            c->lateral=c->lateral<0?-edge:edge;
            c->side=c->side_rem=0;
        }
#ifdef COURSE_HILLS
        if(i<PACK_RIVALS) fly_step(fly,c->distance,c->speed); // The traffic is never so fast.
#endif
    }
}

// A push on the player's body, in Q8 m/s, turns the nose with its distance
// from the centre of mass in Q8 m. Offsets point ahead for a push to the
// right, and to the left for a push forward.
static void pack_twist(int push,int offset) {
    pack_spin+=drive_scale(drive_scale(push*offset,8)*NSFU_LEVER,4);
}
// How hard car i has hit the player. The style points tell the traffic apart, and
// the sparks fly from the place, in Q8 m to the right of the player's middle and ahead.
static int pack_spot[2];
static void pack_knock(int i,int impulse,int right,int ahead) {
    if(mag(impulse)>driver.knock[0]) { pack_spot[0]=right; pack_spot[1]=ahead; }
    for(int k=0;k<(i>=PACK_TRAFFIC?3:2);k++) if(mag(impulse)>driver.knock[k]) driver.knock[k]=mag(impulse);
}
// Axis-aligned contact in the lane frame. Split the impulse between
// both cars and separate the overlap. A persistent pair counts once.
static void pack_hit(int i,int j,unsigned *active) {
    PackCar *a=pack_cars+i,*b=pack_cars+j;
    int dz=pack_gap(b->distance-a->distance);
    if(mag(dz)>1180 || a->done || b->done) return;
#ifdef COURSE_HILLS
    if(mag(flights[i].air-flights[j].air)>120*4096) return; // One of them is above the other.
#endif
    int dx=b->lateral-a->lateral;
    if(mag(dx)>510) return;
    // Column j contains j distinct pairs. Pack all 21 into one word.
    unsigned key=1u<<(((j*(j-1))>>1)+i);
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
            if(j==PACK_PLAYER) { pack_twist(impulse,dx>>1); pack_knock(i,impulse,-(dx>>1),-(dz>>1)); }
            // Off-centre bumper strikes displace the lighter traffic car.
            if(i>=PACK_TRAFFIC) {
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
            if(j==PACK_PLAYER) { pack_twist(impulse,-(dz>>1)); pack_knock(i,impulse,-(dx>>1),-(dz>>1)); }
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
#ifdef NSFU_DRIFT
    if(solo) return;
#endif
    PackCar *p=pack_cars+PACK_PLAYER;
    p->distance=driver.distance; p->lateral=driver.lateral;
    p->speed=driver.speed; p->side=driver.side_speed;
    unsigned active=0;
    pack_spin=0;
    for(int i=0;i<PACK_PLAYER;i++)
        for(int j=i+1;j<PACK_PLAYER+(driver.cooldown<=105);j++) pack_hit(i,j,&active);
    pack_touch=active;
    driver.pitch_rate+=bound((p->speed-driver.speed)>>2,-96,96);
    driver.roll_rate-=bound((p->side-driver.side_speed)>>2,-96,96);
    driver.speed=p->speed;
    driver.side_speed=p->side;
    driver.lateral=p->lateral;
    driver.spin=bound(driver.spin+bound(pack_spin,-60*256,60*256),-200*256,200*256);
    if(active) {
        for(int i=0;i<PACK_PLAYER;i++) {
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
    for(int i=0;i<lineup.rivals;i++) {
        PackCar *c=pack_cars+i;
        if(c->done || c->distance>driver.distance) ++place;
#ifdef NSFU_DRIFT
        if(!attack && !elimination)
#endif
        if(!c->done && c->distance>=LENGTH*laps) c->done=pack_home();
        finished+=!!c->done;
        for(int j=0;j<PACK_RIVALS;j++) if(i!=j) {
            unsigned bit=1u<<(i*3+j);
            int gap=c->distance-pack_cars[j].distance;
            if(gap<-4*256 || ((pack_behind&bit) && gap<4*256)) behind|=bit;
            if((pack_behind&bit) && gap>=4*256 && !c->done) ++JOB->passes;
        }
    }
    pack_behind=behind;
    driver.place=place;
    int late=lineup.limit && driver.ticks>=lineup.limit;
    if(driver.lap>=laps || late) driver.finish=place==1 && !late?1:2;
    else if(lineup.rivals && finished==lineup.rivals) { driver.place=1+lineup.rivals; driver.finish=2; }

#ifdef NSFU_DRIFT
    if(elimination) {
        int d[4];
        for(int i=0;i<3;i++) d[i]=pack_cars[i].distance;
        d[3]=driver.distance;
        driver.place=ko_rank(&knockout,LENGTH,driver.lap,d);
        for(int i=0;i<3;i++) pack_cars[i].done=knockout.out[i];
        if(knockout.out[3]) driver.finish=2;
        else driver.finish=knockout.remaining==1;
    }
#endif

    for(int i=PACK_TRAFFIC;i<PACK_TRAFFIC+lineup.civilians;++i) {
        PackCar *t=pack_cars+i;
        if(driver.distance-t->distance<=40*256) continue;
        int next=driver.distance+(340+(int)(pack_random()&127))*256;
        // Each obstacle excludes at most one candidate. Seven candidates
        // span 144 m, strictly less than even the shortest 256 m circuit.
        for(int attempt=0;attempt<7;++attempt,next+=24*256) {
            int free=1;
            for(int j=0;j<=PACK_PLAYER;++j)
                if(j!=i && mag(pack_gap(next-pack_cars[j].distance))<10*256) free=0;
            if(free) break;
        }
#ifdef COURSE_JUMPS
        next=jumps_clear(next);
#endif
        t->distance=next;
        int edge=bound(pack_edge(section(t->distance)),320,860);
        t->bias=(pack_random()&1)?1:-1;
        t->lateral=t->lane=t->bias*edge;
        t->speed=t->goal=(15+2*(i-PACK_TRAFFIC))*256;
        t->side=t->side_rem=t->forward_rem=0;
        t->cooldown=90+(int)(pack_random()&63);
    }
}
