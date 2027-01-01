/* SPDX-License-Identifier: Apache-2.0
 * What hills and jumps mean for the player's car and for the picture. flight.h has the way of a car through the air.
 */
#pragma once
/* The camera rises with the car, a little late. So one sees that it flies. It comes down twice as fast, or the car would fall out
 * of the picture. */
static struct {
    int camera;    /* How far the camera is above its place, in centimetres. */
    int thud;      /* How hard the player's car has come down in this picture, in Q8 m/s. */
    int rest;      /* The last picture has shown one of its two steps, */
    int late;      /* and these keys went down since then. */
} jump;
#define player_flight (flights[PACK_PLAYER])
#define jumps_rest (jump.rest)
/* How far the player's car is above the road, in centimetres. */
static inline int player_high(void) { return player_flight.air>>12; }

#ifdef NSFU_HUB
/* For a long jump the PC game leaves the car alone. A camera at the side of the road, a metre above it, watches it come while the
 * time runs slowly, and in the middle of the flight the next one takes over. This one follows re-nfsu's camera_jump.cpp in when
 * that happens. There the camera turns with the car and its lens is as long as the car is far away. Here it turns only a little,
 * and its lens is twice that of the street at most. So the cameras stand closer, and the next one takes over when the car has
 * left the picture. The faster the car, the farther away they stand. */
enum {
    WATCH_NEAR=5*256,      /* The car does not come closer to the lens than that, in Q8 metres. */
    WATCH_FIRST=6*256,     /* Where the first camera stands at least, half a second of the way farther from the edge, */
    WATCH_NEXT=12*256,     /* and where each of the others does, 5/8 of a second farther from the car. */
    WATCH_LAST=8*256,      /* The last one stands behind the place where the car comes down. */
    WATCH_OVER=13*256,     /* The first one has the car in its picture until it is that close, */
    WATCH_HIGH=250,        /* if it need not stand higher than that above its usual height, in cm. Lamps are not far above. */
    WATCH_PAUSE=150        /* Pictures from one jump with a camera to the next. */
};
static struct {
    int flight, shot;      /* The jump that it has thought about, and the number of its camera, or zero. */
    int place, left;       /* Where that stands, like the place of a car. */
    int end;               /* Where the last one stands at least. */
    int high, up;          /* How high it flies, and how far the camera is above its usual height, in cm. */
    int pause;
    int x, z, h, dir;      /* Where the car is from there: to the right, ahead and above the road in cm, and its road in 1/1024. */
} watch;

/* Where a car at this place is from a camera. The sums are those of ahead.h for the look back. Without a look there, whether the
 * walls leave the sight free, by the distance of the road from the line between both. */
static int watch_look(int place,int left,int car,int check) {
    int far[16][2], wide[16];
    const int front=2048-(place&2047), gap=physical_gap(place,car), many=(gap+front)>>11, rest=(gap+front)&2047;
    int j=section(place);
    if((unsigned)many>=16) return 0;
    int bend=-bound(course[j].bend,-220,220), dir=-((bend*front)>>11);
    int x=((left*100)>>8)-((((2*dir+bend)*400)>>10)*front>>11), h=(course[j].slope*front)>>11, z=-((front*100)>>8);
    for(int i=0;;i++) {
        const struct Road *r=course+j;
        const int next=bound(dir-bound(r->bend,-220,220),-980,980), way=((dir+next)*400)>>10;
        if(i==many) {
            x+=way*rest>>11; h-=(r->slope*rest)>>11; dir+=(next-dir)*rest>>11;
            break;
        }
        far[i][0]=x; far[i][1]=z; wide[i]=r->width+180;
        x+=way; h-=r->slope; z+=800; dir=next;
        if(--j<0) j=COURSE_COUNT-1;
    }
    watch.x=x-((driver.lateral*100)>>8); watch.z=(gap*100)>>8; watch.h=h; watch.dir=dir;
    if(check) for(int i=1;i<many;i++) if(mag(far[i][0]*watch.z-watch.x*far[i][1])>wide[i]*watch.z) return 0;
    return 1;
}
/* How high above the lens the car is, in cm. */
static int watch_rise(void) { return watch.h+player_high()-view_of[VIEW_JUMP].eye-watch.up; }
/* From 15 to 30 m the car has the same size, as in the PC game. One that flies high is smaller, so that it stays in the picture:
 * not more than 170 pixels above the middle, as long as the lens can be so short. */
static int watch_lens(void) {
    const int high=watch_rise(), lens=watch.z*68>>8, most=high<200?800:(watch.z*inverse[high>>3]>>10)*85>>8;
    return bound(lens<most?lens:most,400,800);
}
/* So many pixels beside the middle of that lens, and above it for this height. */
static int watch_pixels(int cm) { return ((cm*((inverse[watch.z*41>>9]*watch_lens())>>5))>>10)*41>>10; }
/* Put a camera there or a little farther, on the side where it is farther from the car, or on the other one. Posts and trees stand
 * where a sector begins, so the end of one has the best view. It stands as low as it can with the car in the picture. */
static int watch_stand(int shot,int place) {
    place=((place+147)&~2047)+1900;
    const int aside=((course[section(place)].width-120)*655)>>8, side=driver.lateral>0?-aside:aside;
    for(int sign=1;sign>=-1;sign-=2) if(watch_look(place,sign*side,driver.distance,1)) {
        watch.shot=shot; watch.place=place; watch.left=sign*side;
        if(shot==1) watch_look(place,watch.left,place-WATCH_OVER,0);
        /* So high above the lens it is 150 pixels above the middle, when it is not farther than 30 m. */
        const int room=watch.z<1506?watch.z*96>>8:565;
        watch.up=bound(watch.h+(player_flight.rise>0?watch.high:player_high())-view_of[VIEW_JUMP].eye-room,0,WATCH_HIGH);
        watch_look(place,watch.left,driver.distance,0);
        return 1;
    }
    watch.shot=0;
    return 0;
}
/* When the car has just left the ground: how far and how high it will fly, in a time that is not looked at any longer. */
static void watch_ask(void) {
    /* Half, a quarter and three quarters of the way along the curves of the PC game: Q8 m/s, steps, cm and steps again. */
    static const struct { short speed,time,high,ahead; } least[JUMPS_CHOICES]={{0,0,0,0},{9909,120,200,187},{7018,90,150,135},{4126,60,99,82}};
    const int choice=jumps_choice(RECORDS->options);
    Flight f=player_flight;
    int on=driver.distance, rem=0, high=0, time=0;
    watch.flight=1;
    if(!hub_live() || !HUB->worn || choice==JUMPS_NONE || watch.pause || driver.speed<=least[choice].speed) return;
    for(;time<240;time++) {
        on+=drive_integral(driver.speed,&rem);
        if(fly_step(&f,on,driver.speed)!=FLY_AIR) break;
        if(f.air>>12>high && time<least[choice].ahead) high=f.air>>12;
    }
    watch.high=high;
    if(time<=least[choice].time || high<=least[choice].high) return;
    watch.end=on+WATCH_LAST;
    int first=driver.distance+WATCH_FIRST+(driver.speed>>1);
    /* It cannot stand in a gap. */
    const int beyond=fly_beyond(driver.distance,on)+1024;
    if(beyond>first) first=beyond;
    if(!watch_stand(1,first<watch.end?first:watch.end) && !watch_stand(2,watch.end)) return;
    watch.pause=WATCH_PAUSE;
    JOB->watched_from=JOB->frame;
}
/* Once in every picture of a race. */
static void watch_step(void) {
    if(watch.pause) --watch.pause;
    if(!driver.aloft) { watch.flight=watch.shot=0; return; }
    if(!watch.flight) watch_ask();
    else if(watch.shot) {
        int close=watch.place-driver.distance<WATCH_NEAR;
        if(!close) {
            watch_look(watch.place,watch.left,driver.distance,0);
            /* It leaves the picture at the top or beside it. */
            close=watch_pixels(watch_rise())>215 || mag(watch_pixels(watch.x))>520;
        }
        if(close) {
            /* Three sectors more or less make no camera of their own. */
            const int next=driver.distance+WATCH_NEXT+(driver.speed*5>>3);
            if(watch.place>=watch.end) watch.shot=0;
            else watch_stand(watch.shot+1,next+3*2048<watch.end?next:watch.end);
        }
    }
}
#define jumps_slow() (watch.shot!=0)
#else
#define jumps_slow() 0
#endif

/* In slow motion a picture has one step in place of two. The keys of the first one count for the second one as well, and what the
 * player presses in between comes to the one behind it. So the race is the same with and without these cameras. Returns which step
 * of the two comes first in this picture. */
static int jumps_first(int *down) {
    if(jump.rest) {
        jump.late|=*down;
        jump.rest=0;
        return 1;
    }
    *down|=jump.late;
    jump.late=0;
    jump.rest=jumps_slow();
    JOB->added+=jump.rest;
    return 0;
}
static void jumps_restart(void) {
    for(int i=0;i<=PACK_PLAYER;i++) fly_reset(flights+i);
#ifdef NSFU_HUB
    watch.flight=watch.shot=watch.pause=0;
#endif
    jump.camera=jump.thud=jump.rest=jump.late=JOB->lift=JOB->tilt=0;
    JOB->jumps=JOB->watched=JOB->watched_from=JOB->added=0;
    for(int i=0;i<PACK_PLAYER;i++) JOB->aloft[i]=JOB->lean[i]=0;
    driver.pull=0;
    driver.climb=fly_slope(driver.distance);
}
/* Who did not reach the other side goes on there, and so does a driver who gives up in the air. */
static void jumps_rescue(void) {
    const int way=fly_beyond(driver.distance,driver.distance)+1024-driver.distance;
    driver.fetch=way?way:1;
    fly_reset(&player_flight);
    driver.aloft=0;
}
/* In front of every step of the player's car: what the hill does to it. */
static void jumps_pull(void) {
    const int slope=fly_slope(driver.distance);
    if(driver.aloft) { driver.pull=0; driver.grade=slope; return; }
    driver.pull=-(slope*201)>>6; /* 9.81/800 m/s2 for each centimetre, in Q8. */
    drive_road(&driver,slope);
}
/* Behind every step of it. */
static void jumps_step(void) {
    Flight *f=&player_flight;
    if(driver.cooldown==120) { /* Somebody else has put it back on the road. */
        if(f->state==FLY_AIR) jumps_rescue();
        fly_reset(f);
        driver.climb=fly_slope(driver.distance);
        return;
    }
    const int flew=f->flew, state=fly_step(f,driver.distance,driver.speed);
    JOB->jumps+=!flew && f->flew;
    if(state==FLY_LOST) { jumps_rescue(); return; }
    driver.aloft=state==FLY_AIR;
    int way=fly_slope(driver.distance);
    if(driver.aloft) {
        /* The nose follows the way of the car, and down only by half. */
        const int pace=drive_lookup(drive_pace_q16,19,(mag(driver.speed)*205)>>10);
        way=((f->rise*pace>>16)*15)>>7;
        way=bound(way>0?way:way>>1,-240,400);
    }
    driver.climb+=bound(way-driver.climb,-24,24);
    if(state==FLY_LANDED) {
        /* The springs take what they can. */
        driver.heave_rate=-bound(f->hit>>5,0,40);
        if(f->hit>jump.thud) jump.thud=f->hit;
        if(f->hit>3*256) crash=1;
    }
}
/* The camera tips with the road under the car. So a steep way down looks like any other road from there, and what comes at its foot
 * rises in the picture. Up it tips only a little, because the sky ends there, and the road climbs in the picture. JOB->tilt is how
 * much of the slope of every sector this takes away, in the direction of the look. */
enum { TILT_DOWN=-360, TILT_UP=64, TILT_LATE=100 };
static void jumps_tilt(void) {
    static int tilt,back;
    const int slope=facing(driver.climb), goal=bound(slope,TILT_DOWN,TILT_UP);
    if(JOB->view==VIEW_BUMPER || back!=looks_back || JOB->phase==1) tilt=goal;
    else tilt=follow(tilt,goal,2);
    /* The eye must stay above the road behind the car. */
    if(tilt>goal+TILT_LATE) tilt=goal+TILT_LATE;
    back=looks_back;
    JOB->tilt=JOB->view==VIEW_JUMP?0:tilt;
}
/* How far the camera is above its place over the road, and the player's car above its own in the picture, in Q10 metres. */
static int camera_up(void) { return JOB->lift*2621>>8; }
static int car_up(void) { return (player_high()-JOB->lift)*2621>>8; }
/* Nothing that lies on the road under the car belongs there. */
static int car_flies(void) { return JOB->lift>12 || player_high()>12; }
/* Before every picture, with the other cars where it shows them. */
static void jumps_camera(void) {
    const int up=player_flight.air>0?player_high():0;
    if(JOB->view==VIEW_BUMPER || driver.cooldown>=117) jump.camera=up;
    else jump.camera=follow(jump.camera,up,up<jump.camera?1:2);
    JOB->lift=jump.camera;
    jumps_tilt();
#ifdef NSFU_HUB
    if(JOB->view==VIEW_JUMP) {
        ++JOB->watched;
        JOB->focal=watch_lens();
        JOB->lift=watch.up;
        JOB->eye_distance=watch.place; JOB->eye_lateral=watch.left; JOB->eye_segment=section(watch.place);
        JOB->camera_x=320-bound(watch_pixels(watch.x)*7>>3,-160,160);
        JOB->camera_y=207;
        JOB->camera_z=0;
    }
#endif
    /* So much the nose points up against the picture, 18 steps of its angle for each centimetre in 8 m. Those of the other cars get
     * what 10.24 m of their length climb. */
    const int level=facing(JOB->tilt);
    JOB->pitch+=(driver.climb-level)*18;
    for(int i=0;i<PACK_PLAYER;i++) {
        const int high=flights[i].air>>12, slope=JOB->scene[i].speed<0?level:fly_slope(JOB->scene[i].distance);
        JOB->aloft[i]=high>0?high:0;
        JOB->lean[i]=((slope-level)*41)>>5;
    }
#ifdef COURSE_JUMPS
    /* The next gap in the picture. */
    int first=0, many=0, next=24;
    for(int n=0;n<COURSE_JUMPS;n++) {
        const short *at=course_jumps[n];
        int way=looks_back?FROM(segment)+2-at[JUMP_EDGE]:at[JUMP_LAND]+1-FROM(segment);
        if(way<0) way+=COURSE_COUNT;
        if(way>=next) continue;
        next=way;
        first=at[JUMP_EDGE];
        many=at[JUMP_LAND]-first;
    }
    JOB->gap=first; JOB->gaps=many;
#endif
}
