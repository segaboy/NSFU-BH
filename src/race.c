/* SPDX-License-Identifier: Apache-2.0
 * ARM60 input, race management, HUD, and synchronization. See docs/upstream.md.
 */
#define BASE 0
#include "board.h"
#include "course.h"
#ifdef NSFU_DISC
#include "disc.h"
#endif
#include "driving.h"
#include "rival.h"
#include "workers.h"
#ifdef NSFU_HUB
#include "hub.h"
_Static_assert(HUB_STREETS==STREETS && HUB_STREETS_END==STREETS+2*STREETS_BYTES,"the street programs lie elsewhere");
#define hub_live() (HUB->magic==HUB_MAGIC)
#define display_off (hub_live() && HUB->bare)
#define looks_back (JOB->back)
extern volatile uint32_t bss_start[], bss_end[];
#else
#define hub_live() 0
#define display_off 0
#define looks_back 0
#endif
/* While the player looks back, the road runs the other way, and what is on the right of the car lies on the left. */
__attribute__((unused)) static inline int facing(int n) { return looks_back?-n:n; }

#include "inverse.h"
#include "street.h"
#ifdef NSFU_DISC
_Static_assert(SEGMENT_M == 8, "unexpected road scale");
#else
// The street in view and the mirror reach 17 sectors, so an index wraps around at most once.
_Static_assert(COURSE_COUNT >= 24 && COURSE_COUNT <= 4096 && SEGMENT_M == 8, "unexpected road scale");
#endif
static Drive driver;
static Workers w;
static int previous, crash;
// The workers, AI plans, nitrous allowance and music share a 15 Hz batch of
// two live frames. `half` marks the second one. It stops with the race, so
// a pause on either frame resumes the same batch. `tapped` holds presses
// for the next batch, and `batch` is set on the frames that post one.
static int half, tapped, batch, boost_batch;
#ifdef NSFU_TA
static int spare; // The menu has time for one of the jobs that take some milliseconds in this frame.
#endif
#ifndef NSFU_PACK
static int ai_speed,ai_rem,other_rem;
#endif
#include "options.h"
#ifdef NSFU_RECORDS
#include "profile.h"
#include "players.h"
static int circuit; // The place of this course among the records of its kind.
#define option(flag) (RECORDS->options&(flag))
#define own_keys record_keys(RECORDS,hub_live()?EXTRAS:0)
#define keys_changed RECORDS->keys // The texts of the race name some of the usual keys.
#define player_name (hub_live() && *EXTRAS->name?(const char *)EXTRAS->name:"YOU")
#else
#define option(flag) 0
#define own_keys keys_usual
#define keys_changed 0
#define player_name "YOU"
#endif
#define gauges_off (display_off || option(OPTION_NO_GAUGES)) // The dial, and the small ones of the other chips below the car.
#if defined(NSFU_PACK) && defined(NSFU_GEARS)
#define has_lever option(OPTION_LEVER)
#else
#define has_lever 0
#endif
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
#define NSFU_DRIFT
#include "drift_event.h"
#include "knockout.h"
static DriftEvent event;
enum { CIRCUIT, ATTACK, KNOCKOUT, DRIFT_COURSE, DRAG, SPRINT };
static Knockout knockout;
static int mode, queued, personal, new_record;
#ifdef NSFU_HUB
static int unsaved; // The save page has news for the disc's save file.
#endif
#define attack (mode==ATTACK)
#define solo (mode==DRIFT_COURSE)
#define elimination (mode==KNOCKOUT)
// The launch preference lives outside both the guest save and live race state.
#define DRIFT_BOOT 0x18f000
#define DRIFT_TAG 0x54465244u
#ifdef NSFU_DRIFT_COURSE
#include "drift_track.h"
#endif
#endif
#ifdef NSFU_PACK
static int section(int distance);
#include "pack.h"
#ifdef NSFU_DRAG_COURSE
#include "drag.h"
#endif
#include "motion.h"
#include "proximity.h"
#else
#define jumps_slow() 0
#define jumps_first(down) 0
#endif
#ifdef NSFU_HUB
#include "parts.h"
#include "riders.h"
#include "career_race.h"
#include "style_race.h"
#include "quick_race.h"
#include "shake.h"
#include "sparks.h"
#include "smoke.h"
#include "sounds.h"
#ifdef COURSE_HILLS
#include "landing.h"
#endif
#define race_free lineup.free
#define race_full (lineup.rivals==3)
#else
#define race_free 0
#define race_full 1
#define career_live() 0
#define career_lineup()
#define riders_name()
#define rider_mark(i,first) (first)
#define sound_tone(tone)
#define exhaust_flame() JOB->flame
#endif
#include "display.h"
#ifdef NSFU_DRIFT
#include "spray.h"
#include "boost_fx.h"
#endif
#ifdef NSFU_AUX19
#include "aux19.h"
#include "cart19.h"
#include "planes19.h"
#include "bridge19.h"
#include "history19.h"
#endif
#ifdef NSFU_RASTER_BASE
#include "shift_lights.h"
#endif

static void fault(int reason) {
    JOB->fault=reason;
    JOB->phase=6;
    rect(0,0,320,240,INK);
    word(50,87,"BOARD LINK ERROR",3,PINK);
    num(126,127,reason,3,4,WHITE);
    PORT(ARM60_FRAME_PUBLISH)=JOB->frame+1;
    for(;;) IDLE();
}
static void restart(void) {
#ifdef NSFU_HUB
    stats_restart();
#endif
    drive_init(&driver);
    half=tapped=boost_batch=0;
    batch=1;
#ifdef NSFU_AUX19
    history19_index=0;
#endif
    JOB->laps=JOB->selection;
#ifdef NSFU_MIRROR
    JOB->pro=JOB->next_pro;
#endif
#ifdef NSFU_DRIFT
    mode=queued;
    if(elimination) JOB->laps=3;
#endif
#ifdef NSFU_PACK
    lineup_quick(JOB->pro);
    riders_name();
    if(career_live()) career_lineup();
#ifdef NSFU_HUB
    else if(hub_live()) quick_lineup();
#endif
#endif
#ifdef NSFU_DRIFT
#ifdef NSFU_PACK
    driver.drifting=attack || solo;
#endif
    ko_reset(&knockout);
    new_record=0;
#ifdef NSFU_DRIFT_COURSE
    track_reset();
#endif
    drift_reset(&event);
    spray_reset();
    boost_fx_reset();
#endif
    JOB->pace=3;
    JOB->damage=JOB->lane=JOB->street=JOB->launch=JOB->wake=JOB->backup=0;
    JOB->rescue=JOB->marker=JOB->danger=JOB->wind=JOB->delta=JOB->heat=0;
    JOB->opponent=0; JOB->traffic=150*256;
    JOB->rival_lane=780; JOB->collisions=0;
    JOB->boosting=0; JOB->phase=1;
#ifdef NSFU_HUB
    JOB->room=0;
    unsaved=1;
    style_restart();
    shake_restart();
    sparks_restart();
    smoke_restart();
    sounds_restart();
#endif
#ifdef NSFU_PACK
    crash=0;
    pack_start();
#ifdef NSFU_DRAG_COURSE
    drag_setup();
#endif
    JOB->intersections=JOB->wet_lights=JOB->sidewalks=JOB->returns=0;
    JOB->alerts=0; JOB->range_q6=32767;
    camera_reset();
#ifdef COURSE_HILLS
    jumps_restart();
#endif
#else
    ai_rem=ai_speed=other_rem=crash=0;
#endif
    unsigned error=workers_tick(&w,0,0,0,0,0,0,0,1);
    if(error) fault(error);
}
static int section(int distance) {
    int i=distance>>11;
    while(i>=COURSE_COUNT) i-=COURSE_COUNT;
    while(i<0) i+=COURSE_COUNT;
    return i;
}
static void mute(void) {
    unsigned e=workers_mute(&w);
    if(e) fault(e);
}
static void repaint(int step) {
#ifdef NSFU_RECORDS
    int count=paint_count(RECORDS->beaten);
    int paint=JOB->style+step;
    JOB->style=paint<0?count-1:paint==count?0:paint;
    RECORDS->paint=JOB->style;
#else
    (void)step;
    JOB->style^=1;
#endif
}
#ifdef NSFU_DISC
#include "menu.h"
static void course_bind(void) {
    JOB->road=(int)course; JOB->count=COURSE_COUNT;
    JOB->mode=COURSE_FIXTURE;
    JOB->best=0;
}
#endif
static void lever(int down) {
#ifdef NSFU_DRAG_COURSE
    if(!driver.countdown && (down&48)) drag_shift(down&16);
#else
    drive_lever(&driver,down&32,down&16);
#endif
}
#ifdef NSFU_HUB
// The keys for the picture work in the countdown and in the race.
static void view_keys(int down) {
    if(down&PRESS_CAMERA) {
        RECORDS->options=camera_turn(RECORDS->options,1);
        unsaved=1;
    }
    if(down&PRESS_DISPLAY) HUB->bare^=1;
}
#define PLAY_AXES 0x0500000cu
// How far the stick and the triggers of a gamepad go. Everything else goes all the way, also on board v19.
static void sticks(int turn) {
    static const uint8_t action[3]={KEY_LEFT,KEY_GAS,KEY_BRAKE};
    unsigned axes=hub_live()?PORT(PLAY_AXES):0;
    for(int i=0;i<3;i++) {
        int far=key_travel(own_keys,action[i]+(!i && turn>0),axes);
        driver.ease[i]=far?256-far:0;
    }
}
#endif
// Fifteen exchanges a second with the rest of the board.
static void worker_batch(int nitro,int gas,int brake,int turn) {
    batch=1;
    ++JOB->tick;
    int gate=driver.lap*LENGTH+(driver.checkpoint==2?LENGTH:
        drive_fraction(LENGTH,driver.checkpoint?COURSE_SPLIT2_Q24:COURSE_SPLIT1_Q24));
    int gap=JOB->traffic-driver.distance;
    worker_sensors(gap<0?999:(gap>>8),course[section(driver.distance+24*256)].bend,
                   mag(gate-driver.distance)>>8,(JOB->opponent-driver.distance)>>8);
#ifdef NSFU_CREW
    crew_inputs(driver.countdown,driver.speed<0,
#ifdef NSFU_DRAG_COURSE
                0,
#else
                !!(tapped&512),
#endif
                driver.place,driver.checkpoint,
                driver.lap,JOB->progress);
#endif
#ifdef NSFU_PACK
    const int near=section(driver.distance+8*256), far=section(driver.distance+32*256);
    worker_road(course[near].slope,course[far].slope,course[near].bend,course[far].bend);
    proximity_request();
#endif
#ifdef NSFU_DRAG_COURSE
    manual_rpm=drag.rpm;
#endif
    int tyres=!!turn;
#ifdef NSFU_PACK
    // The tyre voice follows the chassis. A quick tap of a key stays quiet.
#ifdef NSFU_DRAG_COURSE
    if(mode!=DRAG)
#endif
    tyres=driver.drift>64?2:mag(driver.slip_angle)>640;
#endif
    manual_gear=has_lever?driver.gear:0;
    unsigned err=workers_tick(&w,mag(drive_kmh(&driver)),gas,brake,tyres,nitro,crash,
                              driver.distance>JOB->opponent,0);
    if(err) fault(err);
    crash=tapped=0;
#ifdef NSFU_PACK
    proximity_read();
    JOB->beam=w.beam;
    JOB->skyline_cut=w.skyline_cut;
#endif
#ifdef NSFU_CREW
    if((unsigned)JOB->tick<=256) {
        PORT(0x186000+4*(JOB->tick-1))=(unsigned)crew_data[10]|(w.wind<<8)|
            ((unsigned)crew_data[11]<<16)|(w.delta<<24);
    }
    JOB->damage=w.damage; JOB->pace=w.pace; JOB->lane=w.lane; JOB->street=w.street;
    JOB->launch=w.launch; JOB->wake=w.wake; JOB->backup=w.backup; JOB->rescue=w.rescue;
    JOB->marker=w.marker; JOB->danger=w.danger; JOB->wind=w.wind; JOB->delta=w.delta;
    JOB->heat=w.heat;
#ifndef NSFU_PACK
    int lane=450+(int)w.lane*76;
    JOB->rival_lane+=bound(lane-JOB->rival_lane,-24,24);
#endif
#endif
#ifdef NSFU_TWINS
    JOB->gate_pulse=w.gate_pulse;
    JOB->urgency=w.urgency;
#endif
#ifdef NSFU_GTE
    JOB->corner_light=w.corner_light;
#endif
#ifdef NSFU_VECTOR
    JOB->closing=w.closing;
    JOB->avoidance=w.avoidance;
#endif
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG) {
        boost_batch=nitro && w.boost && driver.gear>0;
        return;
    }
#endif
    if(!manual_gear) driver.gear=w.gear;
    boost_batch=nitro && w.boost;
#ifdef NSFU_PACK
    if(JOB->phase) pack_plan();
#endif
}
#ifdef NSFU_HUB
#include "front.h"
#define pause_deep front_deep()
#else
#define pause_deep 0
#endif
static void update(int keys) {
    int down=keys&~previous;
    previous=keys;
    // In a race a key means what the player chose. The menus read the usual ones.
    if(JOB->phase==1 || JOB->phase==2) {
        keys=keys_mean(own_keys,keys);
        down=keys_mean(own_keys,down);
    }
    JOB->keys=keys;
    batch=0;
#ifdef NSFU_TA
    spare=1;
#endif
#ifdef NSFU_HUB
    if(!JOB->phase) {
        if(!movie_update(down)) front_update(down);
        front_hide();
        return;
    }
    if(driver.finish) {
        if(down&(64|512)) sound_tone(TONE_SELECT);
        down=style_result(down);
        stats_finish();
    }
    if(driver.finish && career_live()) { career_result(down); return; }
    if(driver.finish && hub_live() && (down&(64|512))) { front_open(PAGE_RACE,RACE_START); return; }
#endif
#ifdef NSFU_DISC
    if(!JOB->phase) { menu_front(down); return; }
    if((down&64) && driver.finish) { menu_open(); return; }
#endif
    if(down&256) { restart(); return; }
    if((down&64) && !pause_deep) {
        sound_tone(JOB->phase==3?TONE_BACK:TONE_NOTICE);
        if(JOB->phase==3) JOB->phase=driver.finish?3+driver.finish:driver.countdown?1:2;
        else {
            mute(); JOB->phase=3;
#ifdef NSFU_HUB
            front_pan=camera_pan;
            front_pause(PAUSE_RESUME);
#endif
#ifdef NSFU_DISC
            menu_row=PAUSE_RESUME;
#endif
        }
        return;
    }
    if(JOB->phase==3) {
#ifdef NSFU_DISC
        menu_pause(down);
        return;
#endif
#ifdef NSFU_HUB
        if(hub_live()) { front_paused(down); return; }
#endif
#ifdef NSFU_DRIFT
        if(mode<=KNOCKOUT && (down&512)) queued=queued==KNOCKOUT?CIRCUIT:queued+1;
#endif
#ifdef NSFU_MIRROR
        if(down&128) JOB->next_pro^=1;
#endif
        if(down&60) repaint((down&40)?1:-1);
#ifdef NSFU_DRIFT
        if(queued!=CIRCUIT && !solo) return;
#endif
        if(down&1) JOB->selection=JOB->selection==3?1:JOB->selection+1;
        if(down&2) JOB->selection=JOB->selection==1?3:JOB->selection-1;
#ifdef NSFU_RECORDS
#ifndef NSFU_DRIFT_COURSE
        if(down&3) RECORDS->laps=JOB->selection;
#endif
#endif
        return;
    }
    if(driver.finish) {
        JOB->phase=3+driver.finish;
#ifdef NSFU_HUB
        if(hub_live()) front_save();
#endif
        return;
    }
#ifdef NSFU_HUB
    if(hub_live()) view_keys(down);
#endif
    static int turn,gas,brake,nitro;
    // The first step of this picture, and the one where it ends.
    const int first=jumps_first(&down), steps=first || !jumps_slow()?FRAME_STEPS:1;
    if(!first) {
        tapped|=down;
        // The arrow keys steer too, unless they shift.
        turn=!!(keys&40)-!!(keys&20); gas=keys&1; brake=!!(keys&2); nitro=(keys|tapped)&128;
        if(has_lever) {
            turn=!!(keys&8)-!!(keys&4);
            lever(down);
        }
#ifdef NSFU_HUB
        sticks(turn);
        driver.hand=!!(keys&PRESS_HAND);
#endif
#ifdef NSFU_PACK
        if(lineup.dry) nitro=0;
#endif
#ifdef HOLD_THROTTLE
        gas=0;
#endif
        if(!half) worker_batch(nitro && gas && !driver.countdown,gas,brake,turn);
        half^=1;
    }
    // The tank is charged per batch. Lifting off still cuts the thrust at once.
    JOB->boosting=boost_batch && gas;
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG) {
        int before=driver.hits;
        driver.hand=0; // A strip has no use for it.
        drag_frame(down,gas,brake,turn);
        if(driver.hits!=before) crash=1;
        JOB->phase=driver.finish?3+driver.finish:driver.countdown?1:2;
        if(driver.finish) mute();
        return;
    }
#endif
    int before=driver.hits;
    for(int i=first;i<steps;i++) {
#ifdef NSFU_DRIFT
        int prior_hits=driver.hits, live=!driver.countdown;
#endif
        if(!driver.countdown && !driver.finish) {
#ifdef NSFU_PACK
            pack_step();
            if(gas && w.slip && driver.speed<16000) driver.speed+=(int)w.slip;
#else
#ifdef NSFU_MIRROR
            ai_speed=drive_ai_controller(ai_speed,w.rival,section(JOB->opponent),w.turn,JOB->pro);
            // A continuous rail scrape dissipates speed on the harder setting.
            if(JOB->pro && driver.contact && driver.speed>256) driver.speed-=24;
#else
            ai_speed=drive_ai_speed(ai_speed,w.rival,section(JOB->opponent),w.turn);
#endif
            if(gas && w.slip && driver.speed<16000) driver.speed+=(int)w.slip;
            JOB->opponent+=drive_integral(ai_speed,&ai_rem);
            JOB->traffic+=drive_integral((17-JOB->pace)*256,&other_rem);
            if(driver.distance-JOB->traffic>32*256) JOB->traffic+=280*256;
            if(mag(JOB->traffic-driver.distance)<900 && mag(driver.lateral+900-JOB->avoidance*75)<390) {
                driver.speed=driver.speed*3/5;
                ++driver.hits; ++JOB->collisions;
                JOB->traffic+=240*256;
            }
#endif
        }
        const struct Road *r=&course[section(driver.distance)];
#ifdef NSFU_PACK
#ifdef COURSE_HILLS
        jumps_pull();
#else
        drive_road(&driver,r->slope);
#endif
        drive_step(&driver,gas,brake,turn,r->bend,!!(down&512) && !i,
            bound(((r->width-90)*655)>>8,320,5632),LENGTH,JOB->laps,-1,JOB->boosting);
#ifdef COURSE_HILLS
        jumps_step();
#endif
        pack_rank();
#ifdef NSFU_DRIFT
#ifdef NSFU_DRIFT_COURSE
        if(live) track_step(driver.hits!=prior_hits || driver.contact || driver.cooldown==120);
#endif
        if(attack && live) {
            int foul=driver.hits!=prior_hits || driver.contact || driver.cooldown==120;
            drift_step(&event,driver.speed,driver.slip_angle,driver.drift,foul);
            // Circuit crossings still feed the map and workers. Only the
            // clock can finish an attack, independent of the racing order.
            driver.finish=event.ticks==DRIFT_DURATION ? (drift_medal(event.score)?1:2) : 0;
            if(driver.finish && event.score>personal) {
                personal=event.score;
                new_record=1;
#ifdef NSFU_RECORDS
                record_drift(RECORDS,circuit,personal);
#endif
            }
        }
#endif
#ifdef COURSE_FINISH
        if(driver.distance<-BACKSTOP) {
            driver.distance=-BACKSTOP;
            if(driver.speed<0) driver.speed=0;
        }
#endif
#ifdef NSFU_HUB
        style_step(live,nitro);
        smoke_step(gas,brake,nitro);
        sounds_step();
#ifdef COURSE_HILLS
        landing_step();
#endif
        quick_step();
#endif
        if(driver.finish) break;
#else
        drive_step(&driver,gas,brake,turn,r->bend,!!(down&512) && !i,
            bound(((r->width-90)*655)>>8,320,5632),LENGTH,JOB->laps,JOB->opponent,JOB->boosting);
#endif
    }
#ifdef NSFU_PACK
    pack_publish();
#endif
    if(driver.hits!=before) crash=1;
    JOB->phase=driver.finish?3+driver.finish:driver.countdown?1:2;
#ifdef NSFU_DRIFT
    if(attack || solo) {
        if(driver.finish) mute();
        return;
    }
#endif
    if(driver.best_lap && (!JOB->best || driver.best_lap<JOB->best)) JOB->best=driver.best_lap;
#ifdef NSFU_RECORDS
    if(driver.best_lap) record_lap(RECORDS,circuit,driver.best_lap);
    // A win counts against all three rivals, and a free run not at all.
    if(driver.finish && !career_live() && !race_free) record_finish(RECORDS,circuit,race_full?driver.finish:2);
#endif
    if(driver.finish) mute();
}
static void snapshot(void) {
#ifdef NSFU_DRIFT
    // Separate diagnostic page preserves the original 164-word RaceBus.
    volatile int *status=(volatile int *)0x187000;
    status[0]=attack; status[1]=queued==ATTACK; status[2]=event.ticks;
    status[3]=event.score; status[4]=event.chain; status[5]=event.multiplier;
    status[6]=event.best_chain; status[7]=event.grace; status[8]=event.banked;
    status[9]=event.lost; status[10]=drift_medal(event.score);
    status[11]=personal; status[12]=new_record;
    status[13]=mode; status[14]=queued;
    status[15]=knockout.remaining; status[16]=knockout.last;
    for(int i=0;i<4;i++) status[17+i]=knockout.out[i];
#ifdef NSFU_DRIFT_COURSE
    status[2]=driver.ticks; status[3]=slide.score; status[4]=slide.chain;
    status[5]=slide.multiplier; status[6]=slide.best_chain; status[7]=slide.grace;
    status[8]=slide.banked; status[9]=slide.lost;
    for(int i=0;i<3;i++) status[21+i]=points[i];
    status[24]=zone_count;
#endif
#endif
    JOB->flame=w.flame; JOB->warning=w.warning; JOB->turn=w.turn;
    JOB->gate=w.gate; JOB->shift=w.shift; JOB->slip=w.slip;
    JOB->gear=manual_gear?manual_gear:w.gear; JOB->rpm=w.rpm; JOB->boost=w.boost; JOB->shake=w.shake;
#ifdef NSFU_PACK
    if(lineup.dry) JOB->boost=0;
#endif
    JOB->rival=w.rival; JOB->lights=w.lights; JOB->skid=w.skid;
#ifdef NSFU_DRAG_COURSE
    JOB->gear=driver.gear;
    JOB->rpm=(drag.rpm*NSFU_RPM_RATIO+32768)>>16;
    status[2]=driver.ticks;
    status[25]=drag.rpm; status[26]=drag.grade; status[27]=drag.shifts;
    status[28]=drag.perfect; status[29]=drag.heat; status[30]=drag.critical;
    status[31]=drag.status; status[32]=drag.top; status[33]=drag.lane;
    status[34]=drag.lanes; status[35]=drag.launch; status[36]=drag.dodges;
    status[37]=drag.best; status[38]=drag.winner; status[39]=drag.push.quality;
#endif

    JOB->speed=drive_kmh(&driver); JOB->hits=driver.hits;
    // Start tones follow the worker batch. Change each digit with its tone.
    JOB->countdown=bound(driver.countdown-(half?FRAME_STEPS:0),0,driver.countdown);
    JOB->place=driver.place; JOB->elapsed=driver.ticks; JOB->checkpoint=driver.checkpoint;
    JOB->wrong=driver.wrong_way; JOB->lap=driver.lap;
    JOB->steer=driver.steer; JOB->segment=section(JOB->distance);
    int m=bound(driver.distance-LENGTH*driver.lap,0,LENGTH)>>8;
    int circuit_win=driver.finish==1;
#ifdef NSFU_DRIFT
    if(attack || solo) circuit_win=0;
    if((mode==DRAG || mode==SPRINT) && driver.lap) circuit_win=1;
#endif
    JOB->progress=circuit_win?133:(m*133)/(LENGTH>>8);
}
#ifdef NSFU_MIRROR
#include "mirror.h"
#endif
#ifdef NSFU_AUX19
// Keep the frames with and without a worker batch on one presentation phase.
// The display wait is not time spent computing the guest frame.
static uint32_t publish_at, display_wait;
#endif
#ifdef NSFU_LINE
#include "line.h"
#endif
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
#include "foreground.h"
#include "ahead.h"
#include "finish.h"
#ifdef NSFU_DRAG_COURSE
#include "barrier.h"
#endif
#endif
#ifdef NSFU_HUB
#include "blur.h"
#endif
/* Wait for the time of a picture, and show it. */
static void publish(int seq) {
#ifdef NSFU_AUX19
    uint32_t ready=TIME;
#ifdef NSFU_HUB
    livery_idle(publish_at);
#endif
    while((int32_t)(TIME-publish_at)<0) IDLE();
    display_wait=TIME-ready;
    if(seq<=4096) PORT(0x18a000+(seq-1)*4)=TIME;
#endif
#ifdef NSFU_HUB
    movie_flip();
#endif
    JOB->frame=seq;
    FENCE();
    PORT(ARM60_FRAME_PUBLISH)=seq;
}
static void render(void) {
    int seq=JOB->frame+1;
    uint32_t start=TIME;
#ifdef NSFU_HUB
    if(movie.step>MOVIE_FADES) { publish(seq); return; }
#endif
#ifdef NSFU_PACK
    if(!JOB->room) { towers_turn(); sky_step(); }
#endif
#ifdef NSFU_HUB
    blur_ready();
#endif
    FENCE(); JOB->request=seq;
#ifdef NSFU_TA
    pvr_prepare();
#endif
#ifdef NSFU_MIRROR
    rear_view();
#endif
#ifdef NSFU_RASTER_BASE
    if(JOB->phase) shift_lights_ready();
#endif
    while(JOB->reply!=seq) {
        if(TIME-start>=120000) fault(51);
        IDLE();
    }
    FENCE();
#ifdef NSFU_HUB
    blur_draw();
#endif
#ifdef NSFU_PACK
#ifdef COURSE_HILLS
    if(!JOB->room) ridge_draw();
#endif
    pvr_field();
#endif
    JOB->render_us=TIME-start;
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
    if(JOB->room) room_draw();
    else {
#ifdef COURSE_JUMPS
        gap_draw();
#endif
        finish_draw();
#ifdef NSFU_DRAG_COURSE
        barrier_draw();
#endif
        foreground_draw();
    }
#endif
    draw_car();
#ifdef NSFU_DRIFT
#ifdef NSFU_PACK
    if(!JOB->room)
#endif
    {
        spray_draw();
        boost_fx_draw();
    }
#endif
    hud();
#ifdef NSFU_AUX19
    bridge19_draw();
    planes19_draw();
    aux19_draw();
    cart19_draw();
    history19_draw();
#endif
#ifdef NSFU_RASTER_BASE
    if(JOB->phase && !gauges_off) shift_lights();
#endif
#ifdef NSFU_PACK
    proximity_draw();
#endif
#ifdef NSFU_DISC
    if(!JOB->phase || JOB->phase==3) menu_draw();
#endif
    publish(seq);
}

#ifdef NSFU_HUB
// scripts/hub.py reads this in the finished program.
__attribute__((used))
static const HubProgram about={{'N','F','B','H','-','P','R','G'},COURSE_NAME,
#ifdef NSFU_DRIFT_COURSE
    DRIFT_COURSE,
#elif defined(NSFU_DRAG_COURSE)
    DRAG,
#elif defined(COURSE_FINISH)
    SPRINT,
#else
    CIRCUIT,
#endif
    LENGTH/2048,(unsigned)radar_nodes};
#endif

__attribute__((section(".boot"),noreturn))
void boot(void) {
#ifdef NSFU_HUB
    // The loader starts this program over the remains of another one.
    for(volatile uint32_t *p=bss_start;p<bss_end;p++) *p=0;
    FENCE();
#endif
#ifdef NATIVE_480
    PORT(PVR2_BASE+0x50)=384;
#ifdef NSFU_TA
    PVR(0x48)=1; PVR(0x4c)=160; PVR(0x60)=0x500000;
#endif
    PORT(PVR2_BASE+0x5c)=(193u<<20)|(479u<<10)|319;
    PORT(PVR2_BASE+0x44)=0x00800005;
    GP1=0; GP1=0x08000027; GP1=0x05000000; GP1=0x03000000;
    GP0=0xe3000000; GP0=0xe4000000|(479<<10)|639; GP0=0xe5000000; GP0=0xe6000000;
#else
    GP1=0; GP1=0x08000001; GP1=0x05000000; GP1=0x03000000;
    GP0=0xe3000000; GP0=0xe403bd3f; GP0=0xe5000000; GP0=0xe6000000;
#endif
#ifdef NSFU_DISC
    JOB->inverse=(int)inverse;
    int unreadable=disc_open();
    if(!unreadable) unreadable=course_load(0);
    if(unreadable) fault(60+unreadable);
    course_bind();
#else
    JOB->road=(int)course; JOB->count=COURSE_COUNT; JOB->inverse=(int)inverse;
#endif
#ifdef NSFU_DRIFT_COURSE
    JOB->mode=2; // Dedicated drift course. No cross streets or centre lines.
#elif defined(NSFU_DRAG_COURSE)
    JOB->mode=3; // One-way strip, no wraparound between the start and finish.
#elif !defined(NSFU_DISC)
    JOB->mode=COURSE_FIXTURE;
#endif
#ifdef NSFU_RECORDS
    record_open(RECORDS);
    if(!hub_live()) record_open_keys(RECORDS,0);
#ifdef NSFU_DRAG_COURSE
    circuit=record_strip(COURSE_NAME);
#elif defined(NSFU_DRIFT_COURSE)
    circuit=record_yard(COURSE_NAME);
#else
    circuit=record_index(COURSE_NAME);
    if(circuit>=0) JOB->best=*record_best(RECORDS,circuit);
#endif
    JOB->selection=RECORDS->laps;
    JOB->style=RECORDS->paint;
#else
    JOB->selection=1;
#endif
#ifdef NSFU_DRIFT
    spray_open();
#ifdef NSFU_HUB
    blur_open();
#endif
#ifdef NSFU_DRIFT_COURSE
    queued=DRIFT_COURSE;
    JOB->selection=1;
#elif defined(NSFU_DRAG_COURSE)
    queued=DRAG;
    JOB->selection=1;
#elif defined(COURSE_FINISH)
    queued=SPRINT;
    JOB->selection=1;
#else
    unsigned preference=PORT(DRIFT_BOOT);
    queued=preference==DRIFT_TAG?ATTACK:preference==0x214f4b4cu?KNOCKOUT:CIRCUIT;
#endif
#if defined(NSFU_RECORDS) && !defined(NSFU_DRAG_COURSE) && !defined(NSFU_DRIFT_COURSE)
    if((unsigned)circuit<RECORD_DRIFTS) personal=*record_drifts(RECORDS,circuit);
#endif
#endif
    uint32_t due=100000;
#ifdef NSFU_AUX19
    unsigned fraction=0;
#endif
#ifdef NSFU_HUB
    front_boot();
    if(hub_live() && HUB->boots) due=TIME+60000; // The other processors are awake.
#endif
#ifdef NSFU_TA
    unsigned light[LIGHTS];
    car_light(light);
    light_mix(LOOKS,light,LIGHT_ROWS);
#endif
    while((int32_t)(TIME-due+50000)<0) IDLE();
#ifdef NSFU_HUB
    /* Without a race to start, an error on the disc has ended the event of a career. */
    if(hub_live() && !HUB->racing && career_live()) career_home();
    else if(hub_live() && !HUB->racing) { front_open(PAGE_MAIN,0); players_ask(); movies_intro(); }
    else
#endif
    restart();
#ifdef NSFU_HUB
    if(hub_live()) HUB->racing=0;
#endif
#ifdef NSFU_DISC
    menu_open();
#endif
    for(;;) {
#ifdef NSFU_HUB
        livery_idle(due);
#endif
        while((int32_t)(TIME-due)<0) IDLE();
        uint32_t start=TIME;
        int keys=PORT(ARM60_PLAY_CONTROLS);
#ifdef NSFU_LINE
        keys=line_keys(keys);
#endif
        update(keys);
        JOB->sim_us=TIME-start;
        JOB->distance=driver.distance;
        JOB->lateral=driver.lateral;
        snapshot();
#ifdef NSFU_PACK
        camera_step();
#endif
#ifdef NSFU_HUB
        if(JOB->phase) car_hidden=JOB->view==VIEW_BUMPER;
#endif
#ifdef NSFU_HUB
        sounds_play();
        shake_play();
        if(!movie.step) songs_play(); // A movie has a sound of its own.
#endif
#ifdef NSFU_AUX19
        publish_at=due+30000;
#endif
        render();
        int cost=(int)(TIME-start);
#ifdef NSFU_AUX19
        cost-=(int)display_wait;
#endif
        if(cost>JOB->max_us) JOB->max_us=cost;
        if(JOB->frame<=4096) PORT(0x181000+(JOB->frame-1)*4)=cost;
#ifdef NSFU_AUX19
        due+=33333;
        if(++fraction==3) { ++due; fraction=0; }
#else
        due+=(JOB->frame&1)?33333:33334;
#endif
#ifdef NSFU_HUB
        if(front_launch==LAUNCH_LOADING) front_leave();
#endif
#ifdef NSFU_DISC
        if(menu_loading) {
            unreadable=course_load(menu_course);
            if(unreadable) fault(60+unreadable);
            course_now=menu_course;
            menu_loading=0;
            course_bind();
            restart();
            due=TIME+1000; // A load is not a late frame.
        }
#endif
        if((int32_t)(TIME-due)>0) { ++JOB->late; due=TIME; }
    }
}
