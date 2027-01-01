/* SPDX-License-Identifier: Apache-2.0
 * The menu of board v22. The player's car cruises along the street in memory
 * behind it, as in the original game. This is phase 0 of a race program. W
 * and S pick a row, A and D change it, Space confirms and E goes back.
 * Another course needs the loader. Another car loads while this one drives. */
#pragma once

enum { PAGE_MAIN, PAGE_RACE, PAGE_GARAGE, PAGE_RECORDS, PAGE_OPTIONS, PAGE_PARTS, PAGE_CONTROLS, PAGE_SOUND, PAGE_SHOW, PAGE_LOOKS,
       PAGE_COAT, PAGE_VINYLS, PAGE_DECALS, PAGE_SONGS, PAGE_MOVIES, PAGE_PLAYERS, PAGE_NAME, PAGE_CREDITS, PAGE_PAUSE, PAGE_CAREER, PAGE_EVENT,
       PAGE_SHOP, PAGE_BEGIN, PAGE_PRIZE, PAGE_RANKS, PAGE_ISSUES, PAGE_COVER }; /* The last eight belong to the career. */
enum { RACE_EVENT, RACE_TRACK, RACE_DIRECTION, RACE_LAPS, RACE_RIVALS, RACE_SKILL, RACE_TRAFFIC, RACE_CATCH, RACE_START, RACE_ROWS };
enum { GARAGE_CAR, GARAGE_TUNE, GARAGE_PARTS, GARAGE_COAT, GARAGE_PAINT, GARAGE_VINYLS, GARAGE_DECALS, GARAGE_DONE, GARAGE_ROWS };
enum { SET_GEARS, SET_SPEED, SET_CAMERA, SET_SHAKE, SET_PAGES, SET_NAME=SET_PAGES+4, SET_CREDITS, SET_ROWS }; /* The last rows open pages. */
enum { SEE_GAUGES, SEE_MAP, SEE_MIRROR, SEE_POSITION, SEE_PLACES, SEE_LAPS, SEE_SPLITS, SEE_STYLE, SEE_BLUR, SEE_JUMPS, SEE_ROWS };
enum { PAUSE_RESUME, PAUSE_AGAIN, PAUSE_OPTIONS, PAUSE_LEAVE, PAUSE_ROWS };
enum { SOUND_MUSIC, SOUND_SONGS, SOUND_VOLUMES, SOUND_ROWS=SOUND_VOLUMES+5 };
enum { SHOP_CAR, SHOP_PARTS, SHOP_COAT=SHOP_PARTS+PARTS, SHOP_LOOKS, SHOP_VINYLS, SHOP_DECALS }; /* Of career_menu.h. */
enum { READ_NOTHING, READ_KIT, READ_MESH, READ_ROW, READ_TEXT, READ_SHAPES, READ_BLOCK, READ_SCENE, READ_RIDE,
       READ_VINYLS, READ_LAYER, READ_PANE, READ_SOUNDS, READ_ROLL, READ_MASK };
enum { LAUNCH_NOT, LAUNCH_FITTING, LAUNCH_PLAYER, LAUNCH_LOADING };

static int front_page, front_row, front_launch;
static int front_empty; /* The game of another player has begun, and its car is not there yet. */
static int front_last[QUICK_KINDS]; /* The course that the player picked last for each kind of event. */
static int front_group;          /* Of the records page. */
static unsigned front_pick, front_reading, front_want, front_tries;
static unsigned front_rows[2];   /* The sectors of the disc at HUB_ROWS, with an engine row and a chassis row. */
static struct { unsigned slot, lba; } front_coming; /* What the drive reads, and where it belongs. */
static unsigned front_broken;    /* A block of the car that cannot be read. */
static unsigned front_race_page; /* The race whose other cars are chosen: one for a quick race, or two plus the event. */
static unsigned cover_mask, cover_lost; /* The first sector of the mask in memory, and of one that cannot be read. */
static uint32_t coat_view[2];    /* The parts that the car on display wears, with the one under the cursor. */
static int front_top=122;        /* Of the first row on a page. */
static int front_pitch=30;       /* From one row to the next. */
static int front_left;           /* How far the rows are to the right of their usual place. */
static int front_turns;          /* The last picture had arrows at the row under the cursor: A and D change it. */
static unsigned career_mix;      /* The player's parts in the career, with the one that the shop shows. */
static unsigned career_told;     /* The sector of briefings in memory, counted from one. */
static void career_enter(void), career_update(int down), career_moved(void), career_back(void), career_paused(void);
static void career_shop(int row);
static int career_rows(void), career_refused(void);
static int career_sure; /* The next Space throws something away. */
static int papers_due;  /* The map of the career has just opened, and may bring magazines. */
static int look_part;            /* What the page with the colors is about: the whole car, or an accent of looks.h, counted from one. */
static void look_dress(void), accent_dress(void), look_open(void), front_looks(int down), front_draw_looks(void);
static int look_here(void), look_rows(void), look_repeat(int down);
static void coat_dress(void), coat_open(void), front_coats(int down), front_draw_coats(void);
static int coat_here(void), coat_listed(void);
static void livery_dress(void), livery_open(void), front_draw_liveries(void);
static int front_liveries(int down), front_wear(void), vinyl_side(void);
static void decal_dress(void), decal_open(void), front_draw_decals(void);
static int decal_here(void), decal_camera(void), decal_side(void), front_decals(int down);
static void prize_dress(void), prize_paint(void);
static int prize_aside(void), prize_shot(void);
static void front_sound(int down), front_songs(int down), front_draw_sound(void), front_draw_songs(void);
static void front_movies(int down), front_draw_movies(void);
static void name_open(int from), name_close(void), front_draw_name(void);
static void players_open(int from), players_close(void), player_go(void), front_draw_players(void);
static int front_name(int down), front_players(int down);
static void credits_open(void), credits_close(void), credits_here(int good), credits_move(void), front_draw_credits(void);
static int credits_wait(void);
static void papers_collect(void), issues_seen(void), papers_update(int down), cover_update(int down), cover_fetch(void);
static int cover_lacks(void);
static int pane_waits(void), pane_work(int left), rims_work(int left);
static int front_part(int kind);
#include "songs.h"
#include "movies.h"
#include "livery.h"
/* Full throttle from a standstill without nitrous, and the grip of the car.
 * They hold for HUB->fitted plus one. */
static struct { int top_kmh, sprint_ms, grip_cg, stop_m; unsigned fitted; } facts;

/* The NES shifts up when its wheel speed, one step per 6 km/h, reaches one of
 * these five bytes. It reads them at $5cf0. The histories of history19.h end
 * before them. */
static void front_gears(void) {
    volatile uint8_t *points=(volatile uint8_t *)0x190090f0u;
    for(int i=0;i<5;i++) {
        unsigned kmh=i<NSFU_GEARS-1?(unsigned)drive_shift_kmh[i]:1524u;
        points[i]=(uint8_t)(1+((kmh*10923)>>16));
    }
}
/* It takes 5 ms in all, so only a page that shows the facts asks for them, and it gets them after a few frames. */
static void front_measure(void) {
    static Drive probe;
    static int ms, sprint;
    static unsigned fitted;
    if(facts.fitted==HUB->fitted+1 || !spare) return;
    spare=0;
    if(fitted!=HUB->fitted+1) {
        fitted=HUB->fitted+1;
        drive_init(&probe);
        ms=sprint=0;
    }
    for(int i=0;i<192;i++,probe.speed+=64) {
        int pull=probe.speed<96*256?drive_force(&probe,1,0)-drive_air(probe.speed):0;
        if(pull<16) {
            facts.fitted=fitted;
            facts.sprint_ms=sprint;
            facts.top_kmh=drive_kmh(&probe);
            facts.grip_cg=((NSFU_GRIP_FRONT+NSFU_GRIP_REAR)*9797)>>16;
            facts.stop_m=(24691*inverse[bound(NSFU_BRAKE>>2,64,2047)])>>16;
            return;
        }
        ms+=(64000*inverse[bound(pull>>1,32,2047)])>>17; /* 64 / pull seconds. */
        if(!sprint && probe.speed>=7111) sprint=ms; /* 100 km/h. */
    }
}
/* How many tunes a car has to choose from. Its own mix needs the table of parts. */
static unsigned front_tunes(unsigned car) {
    const HubCar *entry=HUB_DISC->car+car;
    return entry->mixes.sectors?HUB_OWN+1:entry->tunes;
}
static unsigned front_mix(void) { return career_live()?career_mix:RECORDS->mix[HUB->car]; }
/* What the race has to read for the car on display: one of its tunes, or behind all of them a mix of parts.h. */
static unsigned front_choice(void) {
    unsigned car=HUB->car, tune=HUB->tune;
    return tune==HUB_OWN?(car+1)<<PART_BITS|front_mix():car*HUB_TUNES+tune;
}
_Static_assert((HUB_CARS+1)<1<<(32-PART_BITS) && HUB_CARS*HUB_TUNES<1<<PART_BITS,"a mix looks like another one");
/* Copy the car from its kit to where every race program reads it. */
static void front_fit(void) {
    static unsigned body; /* Whose body is there already, counted from one. */
    const volatile uint32_t *kit=(const volatile uint32_t *)HUB_KIT;
    const volatile uint32_t *rows=(const volatile uint32_t *)HUB_ROWS;
    if(body!=HUB->car+1) for(unsigned i=0;i<HUB_BODY_BYTES/4;i++) PORT(CAR_BODY+4*i)=kit[i];
    body=HUB->car+1;
    kit+=(HUB_BODY_BYTES+HUB->tune*HUB_TUNE_BYTES)/4;
    if(HUB->tune==HUB_OWN) part_fit(front_mix(),rows,rows+PART_SECTOR/4);
    else for(unsigned i=0;i<HUB_TUNE_BYTES/4;i++) PORT(CAR_TUNE+4*i)=kit[i];
    FENCE();
    HUB->fitted=front_choice();
    front_gears();
}
/* Start to read a sector that the player's mix still lacks. */
static int front_mix_lacks(const HubCar *entry) {
    unsigned mix=front_mix();
    unsigned need[]={entry->mixes.lba+part_engine_sector(mix),entry->mixes.lba+part_chassis_sector(mix)};
    if(HUB->tune!=HUB_OWN) return 0;
    for(int i=0;i<2;i++) {
        if(front_rows[i]==need[i]) continue;
        HubLoad row={need[i],1,entry->mixes.target,entry->mixes.offset+i*PART_SECTOR};
        front_rows[i]=0;
        front_coming.slot=i;
        front_coming.lba=need[i];
        front_reading=READ_ROW;
        hub_start(&row,row.target,row.offset);
        return 1;
    }
    return 0;
}

/* -------------------------------------------------- the blocks of the car */

/* How many parts there are of a kind, and the one that the car wears. It cannot go without a body. */
static int front_kinds(int kind) { return SHAPES->first[kind+1]-SHAPES->first[kind]; }
static int front_part(int kind) {
    int number=(int)coat_get(coat_view,kind);
    if(number>=front_kinds(kind) || (kind==BLOCK_BODY && SHAPES->shape[number].lba==front_broken)) return 0;
    return number;
}
/* Whether it has a wide body, and whether this part would lie under that. */
static int front_wide(void) { return front_part(BLOCK_BODY)!=0; }
static int front_under(int kind) { return kind>=BLOCK_FRONT && kind<=BLOCK_SKIRTS && front_wide(); }
/* The first sector of that part, or zero if nobody sees it. */
static unsigned front_block(int kind) {
    unsigned lba=front_under(kind)?0:SHAPES->shape[SHAPES->first[kind]+front_part(kind)].lba;
    return lba==front_broken?0:lba;
}
#include "panes.h"
#include "rims.h"
/* Start to read what the car on display still lacks, into the row that is not on the screen. */
static int front_shapes_lack(const HubCar *entry) {
    if(HUB->shapes_car!=HUB->car) {
        HUB->shapes_car=HUB_ANY;
        front_reading=READ_SHAPES;
        hub_start(&entry->shapes,entry->shapes.target,entry->shapes.offset);
        return 1;
    }
    for(int kind=0;kind<BLOCKS;kind++) {
        unsigned wanted=front_block(kind), row=~block_second>>kind&1;
        if(!wanted || HUB->block[0][kind]==wanted || HUB->block[1][kind]==wanted) continue;
        HubLoad load={wanted,SHAPES->shape[SHAPES->first[kind]+front_part(kind)].sectors,SHAPES->target,block_row[row]+block_place[kind]};
        HUB->block[row][kind]=0;
        HUB->swapped&=~(1u<<(row*BLOCKS+(unsigned)kind));
        if(kind==BLOCK_BODY) HUB->pane[row]=PANE_PACKED;
        if(kind==BLOCK_RIMS) HUB->rims[row]=HUB->track[row]=0;
        front_coming.slot=row<<8|(unsigned)kind;
        front_coming.lba=wanted;
        front_reading=READ_BLOCK;
        hub_start(&load,load.target,load.offset);
        return 1;
    }
    return 0;
}
/* The wheels stand where the body wants them. A wide one has a place in front of its points that says how much further out
 * than usual this is: x for the front wheels and y for the rear ones. */
static void front_track(unsigned second) {
    const unsigned row=second>>BLOCK_RIMS&1, old=HUB->track[row];
    const Shape *b=(const Shape *)(PVR2_VRAM_BASE+block_row[second>>BLOCK_BODY&1]+block_place[BLOCK_BODY]);
    const volatile uint32_t *spot=(const volatile uint32_t *)(b+1);
    const unsigned wide=b->spots?(spot[0]&65535)|spot[1]<<16:0;
    if(wide==old) return;
    HUB->track[row]=wide;
    const int move[2]={(int16_t)(wide>>16)-(int16_t)(old>>16),(int16_t)wide-(int16_t)old};
    b=rims_block((int)row);
    volatile int32_t *at=(volatile int32_t *)(b+1)+3*b->spots;
    for(int list=0;list<2;list++) {
        /* Behind the points of the first list are their uses. */
        for(unsigned count=list?b->points>>16:b->points&65535;count;count--,at+=3) {
            const int aside=move[at[0]>0], y=at[1];
            at[1]=y<0?y-aside:y+aside;
        }
        at+=b->records&65535;
    }
}
/* All of them are there. Show them together, with the picture on their paint, if both are ready for it. */
static int front_wear(void) {
    unsigned worn=0, second=block_second;
    for(int kind=0;kind<BLOCKS;kind++) {
        unsigned wanted=front_block(kind);
        if(!wanted) continue;
        worn|=1u<<kind;
        if(HUB->block[second>>kind&1][kind]!=wanted) second^=1u<<kind;
    }
    if((livery.step && livery.step!=MIX_WEAR) || pane_next()>=0 || rims_next()>=0 || !livery_fits(worn,second)) return 0;
    livery_wear();
    HUB->mesh_car=HUB->car;
    front_track(second);
    if(worn==block_worn && second==block_second) return 1;
    HUB->worn=block_worn=worn;
    HUB->second=block_second=second;
    ++block_changes;
    return 1;
}

/* The side of the car and the camera of room.h for each row of the page with its parts. */
static const struct { uint16_t side, camera; } coat_shot[COAT_KINDS]={
    {39100,ROOM_CLOSE},{6400,ROOM_CLOSE},{13700,ROOM_CLOSE},{37300,ROOM_ABOVE},{36400,ROOM_ABOVE},
    {5900,ROOM_CLOSE},{38200,ROOM_CLOSE},{5500,ROOM_CLOSE},{12700,ROOM_CLOSE},{5000,ROOM_CLOSE},{38200,ROOM_ABOVE}};
/* The same for the paint of a single part, always with the close camera. */
static const uint16_t accent_side[ACCENTS]={5900,12700,5000,12700};
/* The pages with the car beside them. */
static int front_aside(void) {
    int page=front_page;
    return page==PAGE_GARAGE || page==PAGE_PARTS || page==PAGE_LOOKS || page==PAGE_VINYLS || page==PAGE_SHOP || page==PAGE_BEGIN ||
           (page==PAGE_EVENT && !SAVE->car) || (page==PAGE_PRIZE && prize_aside());
}
/* The garage pages show it in the showroom, one plus the camera of room.h. */
static int front_room(void) {
    if(!HUB_DISC->room[0].sectors) return 0;
    if(front_page==PAGE_COAT) return 1+coat_shot[front_row].camera;
    if(front_page==PAGE_PRIZE && !prize_aside()) return 1+coat_shot[prize_shot()].camera;
    if(front_page==PAGE_LOOKS && look_part) return 1+ROOM_CLOSE;
    if(front_page==PAGE_DECALS) return 1+decal_camera();
    if(front_page==PAGE_COVER) return 1+ROOMS+front_row;
    return front_aside()?1+ROOM_ASIDE:0;
}
/* What the PVR2 has to show behind everything: that room, the cover of a magazine, or the sky of the course. */
static const HubLoad *front_scene(void) {
    static HubLoad cover;
    int room=front_room();
    if(room>ROOMS) {
        cover=HUB_DISC->room[0];
        cover.lba=PAPERS->cover[room-ROOMS-1].lba;
        return &cover;
    }
    return room?HUB_DISC->room+room-1:HUB_DISC->course[HUB->course].part+1;
}
static int front_dark(void) { return HUB->have[1]!=front_scene()->lba || cover_lacks(); }

static void front_keep(void) {
    RECORDS->menu_car=HUB->car+1;
    RECORDS->menu_tune=HUB->tune;
}
/* The drive writes the save page to its file while the game goes on. */
static void front_save(void) {
    if(!unsaved || songs_busy() || hub_result()==HUB_PENDING) return;
    unsaved=0;
    if(!career_live()) front_keep(); /* The career has a car of its own. */
    if(HUB_DRIVE(0x04)&16) HUB_DRIVE(0x20)=2;
}

/* Each visit to the page of a race brings other cars. They come last, and nobody sees them before the start. */
static void front_riders(void) {
    unsigned page=front_page==PAGE_RACE?1:front_page==PAGE_EVENT?2+RUN->event:0;
    int lacking;
    if(page && page!=front_race_page) riders_choose(page>1?career_event()->ride:0);
    front_race_page=page;
    lacking=riders_lack();
    if(lacking<0) return;
    HubLoad load={rider(lacking)->where&0xffffff,HUB_RIDE_SECTORS,CAST->target,field_place(lacking)};
    HUB->ride[lacking]=0;
    cover_mask=0;
    front_coming.slot=(unsigned)lacking;
    front_coming.lba=HUB->next[lacking];
    front_reading=READ_RIDE;
    hub_start(&load,load.target,load.offset);
}

/* Start to read the first of so many groups of sounds that is not in memory. */
static int front_sounds_lack(int groups) {
    int group=sounds_lack(groups);
    if(group<0) return 0;
    if(!sound_free(group)) return 1;
    const HubBank *bank=sound_bank(group);
    HubLoad load={bank->lba,bank->sectors,SOUNDS->target,SOUNDS->at[group]};
    front_coming.slot=(unsigned)group;
    front_coming.lba=bank->lba;
    front_reading=READ_SOUNDS;
    hub_start(&load,load.target,load.offset);
    return 1;
}

static int front_complete;       /* The car wears what it should. */
static int front_ready(void) {
    unsigned light[LIGHTS];
    car_light(light);
    return !front_reading && front_complete && !front_dark() && HUB->mesh_car==HUB->car && HUB->fitted==front_choice() && riders_lack()<0 &&
           sounds_lack(SOUND_GROUPS)<0 &&
           !light_left(light) && rims_next()<0;
}
/* Keeps the drive busy with whatever the car on display still lacks. */
static void front_fetch(void) {
    front_complete=0;
    livery.wrong=0;
    if(songs_busy()) return;
    unsigned car=HUB->car, result=hub_result();
    if(front_reading && front_want!=car && result==HUB_PENDING) {
        HUB_DRIVE(0x20)=3; /* The player has moved on to another car. */
        front_reading=READ_NOTHING;
        result=hub_result();
    }
    if(result==HUB_PENDING) return;
    if(front_reading) {
        if(!result) {
            front_tries=0;
            if(front_reading==READ_KIT) HUB->kit_car=front_want;
            else if(front_reading==READ_ROW) front_rows[front_coming.slot]=front_coming.lba;
            else if(front_reading==READ_TEXT) career_told=front_coming.slot;
            else if(front_reading==READ_SHAPES) {
                if(SHAPES->magic==SHAPES_MAGIC) HUB->shapes_car=front_want;
            } else if(front_reading==READ_SCENE) {
                HUB->have[1]=front_coming.lba;
            } else if(front_reading==READ_BLOCK) {
                HUB->block[front_coming.slot>>8][front_coming.slot&255]=front_coming.lba;
            } else if(front_reading==READ_RIDE) {
                rider_loaded((int)front_coming.slot,front_coming.lba);
            } else if(front_reading==READ_VINYLS) {
                livery_arrived(1);
            } else if(front_reading==READ_LAYER) {
                livery.desk[front_coming.slot]=front_coming.lba;
            } else if(front_reading==READ_PANE) {
                pane.desk=front_coming.lba;
            } else if(front_reading==READ_SOUNDS) {
                HUB->sound[front_coming.slot]=front_coming.lba;
            } else if(front_reading==READ_ROLL) {
                credits_here(1);
            } else if(front_reading==READ_MASK) {
                cover_mask=front_coming.lba;
            } else {
                pvr_mesh=pvr_mesh==PVR_MESH?PVR_SPARE:PVR_MESH;
                HUB->mesh=pvr_mesh;
                HUB->mesh_car=front_want;
            }
        } else if(++front_tries>=3 && front_reading==READ_TEXT) {
            /* The event can go on without its briefing. */
            front_tries=0;
            HUB->error=result;
            career_told=front_coming.slot;
            for(int i=0;i<4;i++) *(volatile uint8_t *)(HUB_TEXT+CAREER_TEXT*i)=0;
        } else if(front_tries>=3 && front_reading==READ_BLOCK && ((front_coming.slot&255)!=BLOCK_BODY || front_wide())) {
            /* The car can go without one of its parts. */
            front_tries=0;
            HUB->error=result;
            front_broken=front_coming.lba;
        } else if(front_tries>=3 && front_reading==READ_RIDE) {
            front_tries=0;
            HUB->error=result;
            rider_skip((int)front_coming.slot);
        } else if(front_tries>=3 && (front_reading==READ_VINYLS || front_reading==READ_LAYER)) {
            front_tries=0;
            HUB->error=result;
            if(front_reading==READ_VINYLS) livery_arrived(0);
            else livery_lose(front_coming.lba);
        } else if(front_tries>=3 && front_reading==READ_PANE) {
            front_tries=0;
            HUB->error=result;
            pane.broken[front_coming.slot]=front_coming.lba; /* The window stays as it is. */
        } else if(front_tries>=3 && front_reading==READ_SOUNDS) {
            front_tries=0;
            HUB->error=result;
            HUB->sound[front_coming.slot]=front_coming.lba|SOUND_LOST;
        } else if(front_tries>=3 && front_reading==READ_MASK) {
            front_tries=0;
            HUB->error=result;
            cover_lost=front_coming.lba; /* The car covers the name. */
        } else if(front_tries>=3 && front_reading==READ_ROLL) {
            front_tries=0;
            HUB->error=result;
            credits_here(0);
        } else if(front_tries>=3 && front_reading==READ_SCENE) {
            /* A damaged picture is better than none. */
            front_tries=0;
            HUB->error=result;
            HUB->have[1]=front_coming.lba;
        } else if(front_tries>=3) {
            /* Stay with the car that is complete in memory. */
            front_tries=0;
            front_launch=LAUNCH_NOT;
            HUB->error=result;
            HUB->car=car=HUB->mesh_car;
            if(front_reading==READ_ROW) HUB->tune=0; /* The kit in memory has the tunes. */
        }
        front_reading=READ_NOTHING;
    }
    front_save();
    if(hub_result()==HUB_PENDING || songs_hungry() || movie.step) return;
    if(front_launch==LAUNCH_PLAYER) { player_go(); return; }
    front_want=car;
    livery_plan();
    if(front_sounds_lack(GROUP_COMMON+1)) return; /* The keys have tones. */
    if(front_dark()) {
        const HubLoad *scene=front_scene();
        if(HUB->have[1]==scene->lba) { cover_fetch(); return; }
        HUB->have[1]=0;
        front_coming.lba=scene->lba;
        front_reading=READ_SCENE;
        hub_start(scene,scene->target,scene->offset);
        return;
    }
    const HubCar *entry=HUB_DISC->car+car;
    if(HUB->fitted!=front_choice() && HUB->kit_car==car) {
        if(front_mix_lacks(entry) || !spare) return;
        spare=0;
        front_fit();
    }
    if(HUB->fitted!=front_choice()) {
        HUB->kit_car=HUB_ANY; /* Its sectors arrive one by one. */
        hub_start(&entry->kit,entry->kit.target,entry->kit.offset);
        front_reading=READ_KIT;
    } else if(livery_lacks(entry) || pane_lacks() || (entry->shapes.sectors && front_shapes_lack(entry))) {
        return;
    } else if(!entry->shapes.sectors && HUB->mesh_car!=car) {
        hub_start(&entry->mesh,entry->mesh.target,pvr_mesh==PVR_MESH?PVR_SPARE:PVR_MESH);
        front_reading=READ_MESH;
        return;
    }
    if(front_reading) return;
    front_complete=!entry->shapes.sectors || front_wear();
    if(front_page==PAGE_EVENT && career_told!=1+RUN->event/4) {
        const HubLoad *briefings=&HUB_DISC->briefings;
        HubLoad text={briefings->lba+RUN->event/4,1,briefings->target,briefings->offset};
        front_coming.slot=1+RUN->event/4;
        career_told=0;
        hub_start(&text,text.target,text.offset);
        front_reading=READ_TEXT;
        return;
    }
    if(credits_wait()) {
        const HubLoad text={PAPERS->credits,PAPERS->rolls,0,HUB_CREDITS};
        hub_start(&text,text.target,text.offset);
        front_reading=READ_ROLL;
        return;
    }
    /* The engine of the player's car can wait until there is a race for it. */
    if(front_sounds_lack(front_page==PAGE_RACE || front_page==PAGE_EVENT?SOUND_GROUPS:GROUP_ENGINE)) return;
    if(front_complete && front_page!=PAGE_COVER) front_riders();
}

/* The race program that carries an event. Circuits share one for three. */
static unsigned front_family(unsigned kind) { return kind<DRIFT_COURSE?CIRCUIT:kind; }
/* A free run goes over the streets of the circuits and the sprints. */
static int front_carries(int index,unsigned kind) {
    unsigned event=HUB_DISC->course[index].event;
    return kind==QUICK_FREE?event==CIRCUIT || event==SPRINT:event==front_family(kind);
}
/* What the rivals of this event can do. */
static unsigned front_skill(void) { return quick_skill(EXTRAS->quick[HUB->event],RECORDS->menu_pro); }
/* The race that the course in memory gets. */
static void front_queue(void) {
    queued=HUB->event==QUICK_FREE?HUB_DISC->course[HUB->course].event:HUB->event;
    HUB->pro=(int)front_skill();
    JOB->next_pro=HUB->pro==QUICK_PRO;
}
/* Once per race program, before its first exchange with the workers. */
static void front_boot(void) {
    if(!hub_live()) return;
    front_gears();
    extras_open(EXTRAS);
    record_open_keys(RECORDS,EXTRAS);
    const HubCatalogue *disc=HUB_DISC;
    int first=!HUB->boots;
    if(first) {
        static const HubLoad index={0,HUB_INDEX_SECTORS,0,HUB_CATALOGUE};
        if(hub_read(&index) || disc->magic!=HUB_MAGIC || disc->sectors!=HUB_DRIVE(0x0c) ||
           disc->courses>HUB_COURSES || disc->cars>HUB_CARS || HUB->course>=disc->courses) {
            HUB->magic=0; /* Without its disc, this is the stock race in memory. */
            return;
        }
        /* Without a career on the disc, or without all of it, there is nothing to find at its place. */
        if(disc->career.sectors && hub_read(&disc->career)) *(volatile unsigned *)HUB_CAREER=0;
        if(disc->looks.sectors) hub_read(&disc->looks);
        if(disc->cast.sectors) hub_read(&disc->cast);
        if(disc->style.sectors) hub_read(&disc->style);
        if(disc->makers.sectors) hub_read(&disc->makers);
        if(disc->sounds.sectors) hub_read(&disc->sounds);
        if(disc->songs.sectors) hub_read(&disc->songs);
        if(disc->movies.sectors) hub_read(&disc->movies);
        if(disc->papers.sectors) hub_read(&disc->papers);
        LIVERY->held[0][0]=LIVERY->held[1][0]=0;
        RIMS->block=0;
    }
    if(first || HUB->other) {
        unsigned car=RECORDS->menu_car;
        HUB->car=car && car<=disc->cars?car-1:0;
        HUB->tune=car && RECORDS->menu_tune<front_tunes(HUB->car)?RECORDS->menu_tune:0;
        if(career_here()) career_check(CAREER,SAVE,disc->cars);
        if(HUB->other) unsaved=front_empty=1;
        HUB->other=HUB->bare=0;
    }
    JOB->riders=HUB_DISC->cast.sectors && CAST->magic==CAST_MAGIC;
    sounds_open();
    songs_open();
    if(career_live()) career_mix=career_worn();
    look_dress();
    coat_dress();
    accent_dress();
    livery_dress();
    /* The player comes back here if another course could not be read. */
    if(!front_carries((int)HUB->course,HUB->event)) HUB->event=HUB_DISC->course[HUB->course].event;
    pvr_mesh=HUB->mesh;
    block_worn=HUB->worn;
    block_second=HUB->second;
    block_skin=HUB->skin?SKIN_WORD(HUB->skin):0;
    block_style=LIVERY->held[HUB->skin==livery_place[1]][1];
    front_queue();
}

static int front_wrap(int value,int count) {
    return value<0?count-1:value>=count?0:value;
}
/* Course 2001 is track 1001 driven the other way. */
static int front_reverse(int index) { return HUB_DISC->course[index].name[0]=='2'; }
static int front_turned(int index) {
    const char *name=HUB_DISC->course[index].name;
    for(int i=0;i<(int)HUB_DISC->courses;i++) {
        const char *other=HUB_DISC->course[i].name;
        if(i!=index && other[1]==name[1] && other[2]==name[2] && other[3]==name[3]) return i;
    }
    return index;
}
/* The nearest course to either side that carries an event, driven the same
 * way. Step zero keeps the current one if it does. */
static int front_course(int index,int kind,int step) {
    int reverse=front_reverse(index);
    for(unsigned tried=0;tried<=HUB_DISC->courses;tried++) {
        if(step || tried) index=front_wrap(index+(step?step:1),HUB_DISC->courses);
        if(front_carries(index,(unsigned)kind) && front_reverse(index)==reverse) return index;
    }
    return -1;
}
static void front_choose(int index) {
    front_pick=front_last[front_family(HUB->event)]=index;
}
static void front_event(int step) {
    int kind=HUB->event, next=-1;
    while(next<0) {
        kind=front_wrap(kind+step,QUICK_KINDS);
        next=front_course(front_last[front_family(kind)],kind,0);
    }
    HUB->event=kind;
    front_choose(next);
}

static void front_open(int page,int row) {
    int distance=JOB->distance, lateral=JOB->lateral;
    restart();
    while(distance>=LENGTH) distance-=LENGTH;
    driver.distance=distance;
    driver.lateral=lateral;
    driver.countdown=0;
    JOB->phase=0;
    /* Nobody else is on the street. A negative speed hides a car. */
    for(int i=0;i<PACK_PLAYER;i++) {
        JOB->field[i].speed=-1;
        JOB->field[i].distance=driver.distance;
        JOB->field[i].lateral=1<<15;
    }
    front_page=page; front_row=row;
    front_race_page=0;
    front_pick=HUB->course;
    front_last[HUB_DISC->course[front_pick].event]=front_pick;
    if(HUB->event==QUICK_FREE) front_last[QUICK_FREE]=front_pick;
    front_launch=LAUNCH_NOT;
}
/* The original drives at 50 km/h behind its main menu and at 20 in the
 * garage, and changes by 10 km/h per second. The car stands to the right of
 * the menu, and nearer in the garage. In the showroom it does not move. */
static void front_cruise(void) {
    static int rem, sway;
    int room=front_room(), garage=!room && front_aside();
    const struct Road *r=&course[section(driver.distance)];
    if(room) driver.speed=0;
    else driver.speed+=bound((garage?1422:3556)-driver.speed,-47,24);
    for(int i=0;i<FRAME_STEPS;i++) driver.distance+=drive_integral(driver.speed,&rem);
    if(driver.distance>=LENGTH) driver.distance-=LENGTH;
#ifdef COURSE_JUMPS
    if(jumps_ahead(driver.distance)<16*256) driver.distance=0; /* This is no speed for a ramp. */
#endif
#ifdef COURSE_HILLS
    driver.climb=fly_slope(driver.distance);
#endif
    driver.lateral+=bound(300-driver.lateral,-10,10);
    driver.steer=follow(driver.steer,bound(r->bend*24,-2560,2560),3);
    /* Turn the car to show its flanks. The mesh has no front. */
    if(garage) sway=sway==719?0:sway+1;
    else if(sway) sway=sway>=716 || sway<4?0:sway+(sway<360?-4:4);
    int swing=sway<180?sway:sway<540?360-sway:sway-720;
    driver.heading=follow(driver.heading,swing*28,3);
    camera_pan=follow(camera_pan,-112*256,4);
    camera_pull=follow(camera_pull,garage?-700:0,4);
    JOB->opponent=driver.distance-300*256;
    JOB->traffic=driver.distance+300*256;
    if(!half) { worker_batch(0,0,0,0); spare=0; }
    half^=1;
}

static int front_change(int down) { return !!(down&40)-!!(down&20); }
/* The career comes first if the disc has one. */
static const uint8_t front_pages[]={PAGE_CAREER,PAGE_RACE,PAGE_GARAGE,PAGE_RECORDS,PAGE_OPTIONS};
static int front_first(void) { return !career_here(); }
static void front_main(int down) {
    if(!(down&512)) return;
    int page=front_pages[front_row+front_first()];
    if(page==PAGE_CAREER) { career_enter(); return; }
    front_page=page;
    front_row=page==PAGE_RACE?RACE_START:0;
}
/* Whether the event leaves what a row says to the player. The skill of nobody does not matter. */
static int front_offers(int row) {
    unsigned kind=HUB->event;
    return quick_has(kind,1<<(row-RACE_LAPS)) &&
           ((row!=RACE_SKILL && row!=RACE_CATCH) || quick_rivals(kind,EXTRAS->quick[kind]));
}
static void front_race(int down) {
    int step=front_change(down);
    if((down&512) && front_row==RACE_START) { front_launch=LAUNCH_FITTING; return; }
    if(down&512) step=1;
    if(!step) return;
    HUB->error=0;
    if(front_row==RACE_EVENT) front_event(step);
    if(front_row==RACE_TRACK) front_choose(front_course(front_pick,HUB->event,step));
    if(front_row==RACE_DIRECTION) front_choose(front_turned(front_pick));
    if(!front_offers(front_row)) return;
    unsigned kind=HUB->event, word=EXTRAS->quick[kind];
    if(front_row==RACE_LAPS) {
        int laps=kind==CIRCUIT?(int)RECORDS->laps:1;
        word=quick_turn_laps(kind,word,&laps,step);
        if(kind==CIRCUIT) RECORDS->laps=(unsigned)laps;
    }
    if(front_row==RACE_RIVALS) word=quick_turn_rivals(word,step);
    if(front_row==RACE_SKILL) word=quick_turn_skill(word,RECORDS->menu_pro,step);
    if(front_row==RACE_TRAFFIC) word=quick_turn_traffic(kind,word,step);
    if(front_row==RACE_CATCH) word^=QUICK_ALONE;
    EXTRAS->quick[kind]=word;
}
static void front_garage(int down) {
    int step=front_change(down);
    if((down&512) && front_row==GARAGE_DONE) {
        front_page=PAGE_RACE;
        front_row=RACE_START;
        unsaved=1;
        return;
    }
    if((down&512) && front_row==GARAGE_PARTS && front_tunes(HUB->car)>HUB_OWN) {
        /* The first mix of a car starts from the tune on display. */
        if(!RECORDS->mix[HUB->car] && HUB->tune<HUB_OWN) RECORDS->mix[HUB->car]=part_tune(HUB->tune);
        HUB->tune=HUB_OWN;
        front_page=PAGE_PARTS;
        front_row=0;
        return;
    }
    if((down&512) && front_row==GARAGE_COAT && coat_here()) { coat_open(); return; }
    if((down&512) && front_row==GARAGE_PAINT && look_here()) { look_open(); return; }
    if((down&512) && front_row==GARAGE_VINYLS && livery_here()) { livery_open(); return; }
    if((down&512) && front_row==GARAGE_DECALS && decal_here()) { decal_open(); return; }
    if(down&512) step=1;
    if(!step) return;
    HUB->error=0;
    if(front_row==GARAGE_CAR) {
        HUB->car=front_wrap(HUB->car+step,HUB_DISC->cars);
        if(HUB->tune>=front_tunes(HUB->car)) HUB->tune=0;
    }
    if(front_row==GARAGE_TUNE) HUB->tune=front_wrap(HUB->tune+step,front_tunes(HUB->car));
    if(front_row==GARAGE_PAINT && !look_here()) repaint(step);
}
/* Every race has at least the smallest bottle of nitrous. */
static unsigned front_level(int part) {
    unsigned level=part_choice(RECORDS->mix[HUB->car],part);
    return part==PART_NITROUS && !level?1:level;
}
static void front_fit_parts(int down) {
    int step=front_change(down), least=front_row==PART_NITROUS;
    if(down&512) step=1;
    if(!step) return;
    HUB->error=0;
    RECORDS->mix[HUB->car]=part_choose(RECORDS->mix[HUB->car],front_row,
                                       (unsigned)(least+front_wrap((int)front_level(front_row)-least+step,(int)part_choices(front_row)-least)));
}
/* The records come in groups: circuits, sprints and drag strips, each of them
 * with a page for the other direction, and the drift tracks. The statistics are the last page. */
enum { GROUP_CIRCUITS, GROUP_SPRINTS=2, GROUP_STRIPS=4, GROUP_YARDS=6, GROUP_STATS, GROUPS, GROUP_STATS_ROWS=7 };
static int front_group_of(const HubCourse *c) {
    return c->event==DRIFT_COURSE?GROUP_YARDS:(c->name[0]=='2')+
           (c->event==SPRINT?GROUP_SPRINTS:c->event==DRAG?GROUP_STRIPS:GROUP_CIRCUITS);
}
static int front_group_size(int group) {
    int count=0;
    if(group==GROUP_STATS) return GROUP_STATS_ROWS;
    for(unsigned i=0;i<HUB_DISC->courses;i++) count+=front_group_of(HUB_DISC->course+i)==group;
    return count;
}
static void front_records(int down) {
    int step=front_change(down);
    if(step) do front_group=front_wrap(front_group+step,GROUPS); while(!front_group_size(front_group));
}
/* The pages behind the last rows of the options, and the row of the one that is open. */
static const uint8_t front_sets[SET_ROWS-SET_PAGES]={PAGE_SHOW,PAGE_SOUND,PAGE_MOVIES,PAGE_CONTROLS,PAGE_PLAYERS,PAGE_CREDITS};
static int front_set(void) {
    int row=SET_ROWS;
    while(--row>=SET_PAGES && front_sets[row-SET_PAGES]!=front_page) {}
    return row; /* One less than SET_PAGES for any other page. */
}
static void front_options(int down) {
    static const uint16_t flag[]={OPTION_LEVER,OPTION_MILES,0,OPTION_STILL};
    if(front_row<SET_PAGES) {
        int step=down&512?1:front_change(down);
        if(step) RECORDS->options=front_row==SET_CAMERA?camera_turn(RECORDS->options,step):RECORDS->options^flag[front_row];
    } else if(down&512) {
        int page=front_sets[front_row-SET_PAGES];
        if((page==PAGE_MOVIES && !movies_here()) || (page==PAGE_CREDITS && !papers_here())) return;
        if((page==PAGE_MOVIES || page==PAGE_CREDITS) && JOB->phase) return;
        front_page=page;
        front_row=0;
        if(page==PAGE_PLAYERS) {
            if(JOB->phase) name_open(PAGE_OPTIONS); /* Nobody else can take over in the middle of a race. */
            else players_open(PAGE_OPTIONS);
        }
        if(page==PAGE_CREDITS) credits_open();
    }
}
/* The instruments of a race and the blur, each with a switch. Below them the camera for jumps has four choices. */
static const uint16_t front_seen[SEE_JUMPS]={OPTION_NO_GAUGES,OPTION_NO_MAP,OPTION_NO_MIRROR,OPTION_NO_POSITION,OPTION_NO_PLACES,
    OPTION_NO_LAPS,OPTION_NO_SPLITS,OPTION_NO_STYLE,OPTION_SHARP};
static void front_show(int down) {
    const int step=down&512?1:front_change(down);
    if(step) RECORDS->options=front_row==SEE_JUMPS?jumps_turn(RECORDS->options,step):RECORDS->options^front_seen[front_row];
}
static void front_controls(int down) {
    /* While the player tries keys for one action, each of the others gets its own back. */
    static KeyMap before;
    static int row=-1;
    int step=down&512?1:front_change(down);
    KeyMap map=own_keys;
    if(row!=front_row) { row=front_row; before=map; }
    if(!step) return;
    map=key_give(before,front_row,front_wrap(key_for(map,front_row)+step,KEYS));
    RECORDS->keys=map.word[0];
    EXTRAS->keys=map.word[1];
}
/* From the page for one row of the garage or of the career's shop back to that row. */
static void front_return(int garage,int shop) {
    if(career_live()) { career_shop(shop); return; }
    front_page=PAGE_GARAGE;
    front_row=garage;
    unsaved=1;
}
/* What the keys do on the page that is open. */
static void front_keys(int down) {
    static const uint8_t rows[]={5,RACE_ROWS,GARAGE_ROWS,1,SET_ROWS,PARTS,KEYS,SOUND_ROWS,SEE_ROWS};
    int career=front_page>=PAGE_CAREER;
    if(front_page==PAGE_VINYLS) {
        if(!front_liveries(down)) front_return(GARAGE_VINYLS,SHOP_VINYLS);
    } else if(front_page==PAGE_DECALS) {
        if(!front_decals(down)) front_return(GARAGE_DECALS,SHOP_DECALS);
    } else if(front_page==PAGE_NAME) {
        if(!front_name(down)) name_close();
    } else if(front_page==PAGE_PLAYERS) {
        if(!front_players(down)) players_close();
    } else if(front_page==PAGE_CREDITS) { /* Its lines move on their own. */
        if(down&64) credits_close();
    } else if(front_page==PAGE_COVER) {
        cover_update(down);
    } else if(down&3) {
        int count=career?career_rows():front_page==PAGE_LOOKS?look_rows():front_page==PAGE_COAT?COAT_KINDS:
                  front_page==PAGE_SONGS?SONGS->count:front_page==PAGE_MOVIES?MOVIES->count:rows[front_page]-(front_page==PAGE_MAIN && front_first());
        front_row=front_wrap(front_row+((down&2)?1:-1),count);
        if(career) career_moved();
        if(front_page==PAGE_LOOKS) front_looks(down&3);
        if(front_page==PAGE_COAT) coat_dress();
    } else if(career) {
        if(down&64) career_back();
        else career_update(down);
    } else if((down&64) && front_page==PAGE_PARTS) {
        front_return(GARAGE_PARTS,SHOP_PARTS);
    } else if((down&64) && front_page==PAGE_LOOKS) {
        front_return(GARAGE_PAINT,SHOP_LOOKS);
    } else if((down&64) && front_page==PAGE_COAT) {
        front_return(GARAGE_COAT,SHOP_COAT);
    } else if((down&64) && front_set()>=SET_PAGES) {
        front_row=front_set();
        front_page=PAGE_OPTIONS;
        unsaved=1;
    } else if((down&64) && front_page==PAGE_SONGS) {
        front_page=PAGE_SOUND;
        front_row=SOUND_SONGS;
        unsaved=1;
    } else if((down&64) && front_page!=PAGE_MAIN) {
        front_row=front_page-front_first();
        front_page=PAGE_MAIN;
        unsaved=1;
    } else if(front_page==PAGE_MAIN) front_main(down);
    else if(front_page==PAGE_RACE) front_race(down);
    else if(front_page==PAGE_GARAGE) front_garage(down);
    else if(front_page==PAGE_RECORDS) front_records(down);
    else if(front_page==PAGE_PARTS) front_fit_parts(down);
    else if(front_page==PAGE_OPTIONS) front_options(down);
    else if(front_page==PAGE_SHOW) front_show(down);
    else if(front_page==PAGE_LOOKS) front_looks(down);
    else if(front_page==PAGE_COAT) front_coats(down);
    else if(front_page==PAGE_SOUND) front_sound(down);
    else if(front_page==PAGE_SONGS) front_songs(down);
    else if(front_page==PAGE_MOVIES) front_movies(down);
    else front_controls(down);
}
/* Their tones. page is the one on which they were pressed. */
static void front_tones(int down,int page) {
    if(down&3) { if(page!=PAGE_RECORDS) sound_tone(down&1?TONE_UP:TONE_DOWN); }
    else if(down&64) { if(page!=PAGE_MAIN) sound_tone(TONE_BACK); }
    else if(down&512) { if(page!=PAGE_RECORDS) sound_tone((page>=PAGE_CAREER && career_refused()) || (page==PAGE_ISSUES && front_page==page)?TONE_NOTICE:TONE_SELECT); }
    else if((down&60) && (front_turns || (page>=PAGE_LOOKS && page<PAGE_CAREER))) sound_tone(down&20?TONE_LEFT:TONE_RIGHT);
}
static void front_update(int down) {
    int page=front_page;
    if(page>=PAGE_LOOKS && page<PAGE_CAREER) down=look_repeat(down);
    if(page!=PAGE_LOOKS) look_dress();
    if(page!=PAGE_COAT) coat_dress();
    if(page!=PAGE_LOOKS) accent_dress();
    livery_dress();
    /* To start is enough work for one frame, so the street behind the menu stands still in it. */
    if(front_launch==LAUNCH_FITTING && front_ready()) {
        /* A course in memory starts at once. One picture says that another
         * one loads, and stays up until its race program draws. */
        if(front_pick!=HUB->course) { front_launch=LAUNCH_LOADING; mute(); return; }
        front_queue();
        JOB->selection=queued<DRIFT_COURSE?RECORDS->laps:1;
        restart();
        return;
    }
    front_cruise();
    front_fetch();
    if(!JOB->room) room_enter();
    JOB->room=front_room();
    if(JOB->room>ROOMS) room_shot=PAPERS->cover[JOB->room-ROOMS-1].turn;
    room_turn(page==PAGE_COAT?coat_shot[front_row].side:page==PAGE_PRIZE && !prize_aside()?coat_shot[prize_shot()].side:page==PAGE_VINYLS?vinyl_side():page==PAGE_DECALS?decal_side():
              page==PAGE_LOOKS && look_part?accent_side[look_part-1]:-1);
    if(front_launch) return;
    front_keys(down);
    front_tones(down,page);
    if(front_page==PAGE_CREDITS) credits_move();
    if(front_page==PAGE_CAREER && front_complete && papers_due) papers_collect();
    issues_seen();
}
/* The car would cover the wide pages, and must not stand below another one's name. The first event of the career shows the one on loan. */
static void front_hide(void) {
    int page=front_page;
    block_mask=!JOB->phase && page==PAGE_COVER && cover_mask==PAPERS->cover[front_row].lba+COVER_SECTORS?field_place(0):0;
    /* A short list of events ends above the car. */
    car_hidden=!JOB->phase && (page==PAGE_RECORDS || page==PAGE_SONGS || page==PAGE_MOVIES || page==PAGE_CREDITS || page==PAGE_ISSUES || (page==PAGE_CAREER && career_rows()>8) ||
                               (page==PAGE_EVENT && SAVE->car) || HUB->mesh_car!=HUB->car || front_dark() || movie.step);
}
/* Called behind the last picture. The loader never returns. */
static void front_leave(void) {
    HUB->wanted=front_pick;
    HUB->racing=!HUB->other;
    while(songs_busy()) IDLE();
    FENCE();
    ((void (*)(void))HUB_LOADER)();
    __builtin_unreachable();
}
/* The pause of a race has a menu of its own, and the options behind it. The car makes room for these. */
static int front_pan;
static void front_pause(int row) {
    front_page=PAGE_PAUSE;
    front_row=row;
    front_launch=LAUNCH_NOT;
    career_sure=0;
}
/* Whether the key for the pause closes a page of the options, and not the pause. */
static int front_deep(void) { return hub_live() && JOB->phase==3 && front_page!=PAGE_PAUSE; }
static void front_paused(int down) {
    int page=front_page;
    camera_pan=follow(camera_pan,page==PAGE_PAUSE?front_pan:-112*256,3);
    if(page!=PAGE_PAUSE) {
        front_keys(down);
        front_tones(down,page);
        if(front_page!=PAGE_MAIN) return;
        front_pause(PAUSE_OPTIONS);
        manual_gear=has_lever?JOB->gear:0;
        return;
    }
    front_tones(down&515,page);
    if(down&3) front_pause(front_wrap(front_row+((down&2)?1:-1),PAUSE_ROWS));
    else if(down&512) {
        if(front_row==PAUSE_RESUME) JOB->phase=driver.countdown?1:2;
        else if(front_row==PAUSE_OPTIONS) { front_page=PAGE_OPTIONS; front_row=0; }
        else if(!career_sure) career_sure=1;
        else if(front_row==PAUSE_AGAIN) restart();
        else if(career_live()) career_paused();
        else front_open(PAGE_RACE,RACE_START);
    }
}

/* ------------------------------------------------------------- drawing --- */

static int front_width(const char *p) {
    int w=0;
    while(*p) w+=h_advance(*p++);
    return w;
}
/* Letters at twice the size of the sheet. */
static void front_title(int x,int y,const char *p,unsigned ink) {
    for(;*p;++p) {
        int c=*p, n=c>='0' && c<='9'?c-'0':c>='A' && c<='Z'?c-'A'+10:c=='-'?36:-1;
        if(n>=0) {
            unsigned u=(n%18)*14, v=208+n/18*16;
            GP0=0x2e000000|RGB(ink);
            GP0=rawxy(x,y);       GP0=H_CLUT|u|(v<<8);
            GP0=rawxy(x+28,y);    GP0=(H_TEX<<16)|(u+14)|(v<<8);
            GP0=rawxy(x,y+30);    GP0=u|((v+15)<<8);
            GP0=rawxy(x+28,y+30); GP0=(u+14)|((v+15)<<8);
        }
        x+=c==' '?10:c=='I'?14:20;
    }
}
static int front_broad(const char *p) {
    int w=0;
    for(;*p;++p) w+=*p==' '?10:*p=='I'?14:20;
    return w;
}
/* A number with a comma behind the thousands. Returns where it begins. */
static int front_sum(int right,int y,unsigned value,unsigned ink) {
    int digits=0;
    do {
        if(digits==3 || digits==6) {
            right-=5;
            h_char(right,y,',',ink);
        }
        right-=10;
        h_char(right-2,y,'0'+value%10,ink);
        value/=10;
        ++digits;
    } while(value);
    return right;
}
static void front_arrow(int x,int y,int side,unsigned rgb) {
    front_turns=1;
    tri(rawxy(x+side*7,y+6),rawxy(x,y),rawxy(x,y+12),rgb);
}
static void front_line(int row,const char *label,const char *value,int fixed) {
    int on=row==front_row && !front_launch, y=front_top+front_pitch*row;
    if(on) {
        h_slash(front_left+30,y-5,272,25,0x123f58);
        h_slash(front_left+24,y-5,5,25,0x55eafa);
    }
    h_text(front_left+46,y,label,on?H_WHITE:H_COOL);
    if(!value) return;
    h_text(front_left+280-front_width(value),y,value,on && !fixed?H_GOLD:H_WHITE);
    if(on && !fixed) {
        front_arrow(front_left+272-front_width(value),y+2,-1,0xffcb45);
        front_arrow(front_left+286,y+2,1,0xffcb45);
    }
}
/* The last decimals digits of a number follow a point. */
static void front_bar(int y,const char *label,int part,unsigned number,int decimals,const char *unit) {
    unsigned whole=decimals==2?number/100:decimals?number/10:number;
    int x=560;
    h_text(404,y,label,H_COOL);
    if(decimals) {
        h_number(x,y,number,decimals,H_WHITE);
        x-=10*decimals+6;
        h_char(x-4,y,'.',H_WHITE);
    }
    h_number(x,y,whole,whole>99?3:whole>9?2:1,H_WHITE);
    h_text(565,y,unit,H_COOL);
    h_line(404,y+18,204,5,0x24384f);
    h_line(404,y+18,bound(part,4,204),5,0x55eafa);
}
/* The disc's maps are 256 wide, and 176 pixels are free above the text. */
static int front_spot(int at) { return (at*11)>>4; }
/* The route that scripts/hub.py took from the course's radar. It leaves the start in gold. */
static void front_map(const HubCourse *c,int x,int y) {
    int n=c->points, open=c->event==DRAG || c->event==SPRINT;
    for(int pass=0;pass<2;pass++) {
        int wide=pass?1:3;
        for(int i=0;i<n;i++) {
            const uint8_t *a=c->map[i], *b=c->map[i+1<n?i+1:0];
            if(i+1==n && open) break;
            int ax=x+front_spot(a[0]), ay=y+front_spot(a[1]), bx=x+front_spot(b[0]), by=y+front_spot(b[1]);
            /* A square pen: widen along the axis that the piece crosses. */
            int flat=mag(bx-ax)>mag(by-ay), px=flat?0:wide, py=flat?wide:0;
            quad(rawxy(ax-px,ay-py),rawxy(ax+px,ay+py),rawxy(bx-px,by-py),rawxy(bx+px,by+py),
                 !pass?0x17527a:i<5?0xffcb45:0xd9f4ff);
        }
    }
    if(!n) return;
    h_line(x+front_spot(c->map[0][0])-3,y+front_spot(c->map[0][1])-3,7,7,0xffcb45);
    if(open) for(int i=0;i<9;i++)
        h_line(x+front_spot(c->map[n-1][0])-4+3*(i%3),y+front_spot(c->map[n-1][1])-4+3*(i/3),3,3,i&1?0x02091a:0xffffff);
}
static void front_time(int x,int y,unsigned ticks) {
    if(ticks) h_clock(x,y,ticks,H_WHITE);
    else h_text(x,y,"--:--.--",H_COOL);
}

static const char *const front_events[QUICK_KINDS]={"CIRCUIT","DRIFT ATTACK","LAP KNOCKOUT","DRIFT TRACK","DRAG","SPRINT","FREE RUN"};
static const char *const front_levels[]={"STOCK","LEVEL 1","LEVEL 2","LEVEL 3","MY PARTS"};
static const char *const front_parts[PARTS]={"WEIGHT","SUSPENSION","ENGINE","TURBO","NITROUS","ECU","GEARBOX",
    "TIRES","BRAKES"};
/* How far a part is tuned. The unique one comes on top of the level. */
static const char *front_tuned(unsigned mix,int part) {
    static const char *const unique[]={"UNIQUE","UNIQUE 1","UNIQUE 2","UNIQUE 3"};
    return part_unique(mix,part)?unique[part_level(mix,part)]:front_levels[part_level(mix,part)];
}

/* A row of the race page whose value the event may leave to the player. */
static void front_choice_line(int row,const char *label,const char *value) { front_line(row,label,value,!front_offers(row)); }
static void front_draw_race(void) {
    static const char *const goal[QUICK_KINDS]={0,"LINK SLIDES FOR A MINUTE","THE LAST CAR IS OUT EACH LAP","SLIDE THROUGH THE ZONES",
        "SHIFT IN THE GREEN","FIRST TO THE FINISH LINE"};
    static const char *const beat[]={"SET YOUR BEST TIME","BEAT ONE CAR TO THE LINE","BEAT TWO CARS TO THE LINE","BEAT THREE CARS TO THE LINE"};
    static const char *const number[]={"NONE","1","2","3","4","5","6","7","8","9"};
    static const char *const skill[QUICK_SKILLS]={"CLUB","PRO","SEMI PRO"};
    static const char *const traffic[]={"NONE","LIGHT","MEDIUM","HEAVY"};
    const HubCourse *c=HUB_DISC->course+front_pick;
    int kind=HUB->event, index=record_index(c->name), strip=record_strip(c->name), yard=record_yard(c->name);
    unsigned word=EXTRAS->quick[kind];
    int laps=quick_laps(kind,word,kind==CIRCUIT?(int)RECORDS->laps:1), rivals=quick_rivals(kind,word);
    int open=c->event==SPRINT || c->event==DRAG;
    front_line(RACE_EVENT,"EVENT",front_events[kind],0);
    front_line(RACE_TRACK,"TRACK",c->title,front_course(front_pick,kind,1)==(int)front_pick);
    front_line(RACE_DIRECTION,"DIRECTION",front_reverse(front_pick)?"REVERSE":"FORWARD",
               front_turned(front_pick)==(int)front_pick);
    front_choice_line(RACE_LAPS,open?"ROUTE":kind==ATTACK?"TIME":"LAPS",open?"ONE WAY":kind==ATTACK?"60 SECONDS":
                      kind==QUICK_FREE?"NO LIMIT":number[laps]);
    front_choice_line(RACE_RIVALS,"RIVALS",kind==ATTACK?"DO NOT SCORE":number[rivals]);
    front_choice_line(RACE_SKILL,"SKILL",front_offers(RACE_SKILL)?skill[front_skill()]:"-");
    front_choice_line(RACE_TRAFFIC,"TRAFFIC",traffic[kind==DRIFT_COURSE?0:quick_traffic(kind,word)]);
    front_choice_line(RACE_CATCH,"CATCH UP",!front_offers(RACE_CATCH)?"-":quick_catching(kind,word)?"ON":"OFF");
    front_line(RACE_START,"START",0,0);
    h_text(46,356,kind==QUICK_FREE?open?"LEARN THE WAY":"DRIVE AS LONG AS YOU LIKE":
           kind==CIRCUIT || (kind==SPRINT && !rivals)?beat[rivals]:goal[kind],H_COOL);

    /* The record of this track from the PC game. A drift has it for one lap. */
    unsigned record=papers_here() && kind!=ATTACK && kind!=QUICK_FREE?PAPERS->record[front_pick]*(kind==DRIFT_COURSE?(unsigned)laps:1):0, best;
    h_shade(392,32,224,record?256:238);
    front_map(c,416,44);
    h_text(404,232,"LENGTH",H_COOL);
    h_metres(576,232,c->metres,H_WHITE);
    h_text(581,232,"M",H_COOL);
    h_text(404,250,kind==ATTACK || kind==DRIFT_COURSE?"BEST POINTS":kind==DRAG?"BEST RUN":open?"BEST TIME":"BEST LAP",H_COOL);
    if(kind==ATTACK) best=index<0?0:*record_drifts(RECORDS,index);
    else if(kind==DRIFT_COURSE) best=yard<0?0:*record_points(RECORDS,yard,laps);
    else if(kind==DRAG) best=strip<0?0:*record_run(RECORDS,strip,front_skill()==QUICK_PRO);
    else best=index<0?0:*record_best(RECORDS,index);
    if(kind==ATTACK || kind==DRIFT_COURSE) h_number(606,250,best,6,H_WHITE);
    else front_time(532,250,best);
    if((kind==CIRCUIT || kind==SPRINT) && index>=0 && record_won(RECORDS,index)) h_text(494,250,"WON",H_GOLD);
    if(!record) return;
    h_text(404,268,"RECORD",H_COOL);
    if(kind==DRIFT_COURSE) h_number(606,268,record,6,H_WHITE);
    else front_time(532,268,record);
}
static void front_draw_facts(void) {
    front_measure();
    h_shade(392,32,224,152);
    if(!facts.fitted) return;
    int miles=option(OPTION_MILES);
    front_bar(42,"TOP SPEED",((facts.top_kmh-120)*237)>>8,miles?in_miles(facts.top_kmh):facts.top_kmh,0,miles?"MPH":"KM/H");
    front_bar(78,"0 TO 100",((11000-facts.sprint_ms)*6)>>8,facts.sprint_ms/100,1,"S");
    front_bar(114,"GRIP",(facts.grip_cg-60)*2,facts.grip_cg,2,"G");
    front_bar(150,"100 TO 0",(75-facts.stop_m)*4,facts.stop_m,0,"M");
}
static void front_draw_garage(void) {
    static const char *const paints[]={"1","2","3","4"};
    front_line(GARAGE_CAR,"CAR",HUB_DISC->car[HUB->car].name,0);
    front_line(GARAGE_TUNE,"TUNE",front_levels[HUB->tune],0);
    front_line(GARAGE_PARTS,"PARTS",front_tunes(HUB->car)>HUB_OWN?0:"NOT ON THIS DISC",1);
    front_line(GARAGE_COAT,"BODY AND RIMS",coat_here()?0:"NOT ON THIS DISC",1);
    if(look_here()) front_line(GARAGE_PAINT,"PAINT AND LIGHTS",0,0);
    else front_line(GARAGE_PAINT,"PAINT",paints[JOB->style&3],0);
    front_line(GARAGE_VINYLS,"VINYLS",livery_here()?0:"NOT ON THIS DISC",1);
    front_line(GARAGE_DECALS,"DECALS",decal_here()?0:"NOT ON THIS DISC",1);
    front_line(GARAGE_DONE,"GO RACING",0,0);
    h_text(46,342,!NSFU_DRIVE_REAR?"FRONT WHEEL DRIVE":NSFU_DRIVE_REAR==256?"REAR WHEEL DRIVE":
           "ALL WHEEL DRIVE",H_COOL);
    front_draw_facts();
}
static void front_draw_parts(void) {
    for(int i=0;i<PARTS;i++) front_line(i,front_parts[i],front_level(i)>3?"UNIQUE":front_levels[front_level(i)],0);
    front_draw_facts();
}
/* A row of the statistics. */
static void front_draw_stat(int y,const char *kind,unsigned starts,unsigned wins,unsigned style,unsigned ink) {
    h_text(40,y,kind,ink);
    front_sum(340,y,starts,H_WHITE);
    front_sum(440,y,wins,H_WHITE);
    front_sum(596,y,style,H_WHITE);
}
static void front_draw_stats(void) {
    static const char *const kinds[STATS_KINDS]={"CIRCUIT","SPRINT","DRAG","DRIFT"};
    const volatile Stats *s=&EXTRAS->stats;
    int miles=option(OPTION_MILES), y=134;
    const char *unit=miles?"MILES":"KM";
    unsigned starts=0, wins=0, style=0, tenths=stats_distance(s->metres,miles);
    h_text(280,110,"STARTS",H_COOL);
    h_text(402,110,"WINS",H_COOL);
    h_text(483,110,"STYLE POINTS",H_COOL);
    for(int i=0;i<STATS_KINDS;i++,y+=18) {
        front_draw_stat(y,kinds[i],s->kind[i].starts,s->kind[i].wins,s->kind[i].style,H_COOL);
        starts+=s->kind[i].starts;
        wins+=s->kind[i].wins;
        style+=s->kind[i].style;
    }
    h_line(40,y+1,560,1,0x43617c);
    front_draw_stat(y+5,"ALL RACES",starts,wins,style,H_WHITE);
    y+=36;
    h_text(40,y,"LOST",H_COOL);
    front_sum(200,y,starts-wins,H_WHITE);
    h_text(300,y,"WON",H_COOL);
    h_number(521,y,(unsigned)stats_percent(wins,starts),wins && wins==starts?3:2,H_WHITE);
    h_text(526,y,"PERCENT",H_COOL);
    y+=18;
    h_text(40,y,"CARS TOTALLED",H_COOL);
    front_sum(200,y,s->totaled,H_WHITE);
    h_text(300,y,"DISTANCE",H_COOL);
    int right=591-front_width(unit);
    h_text(596-front_width(unit),y,unit,H_COOL);
    h_number(right,y,tenths,1,H_WHITE);
    h_char(right-20,y,'.',H_WHITE);
    front_sum(right-16,y,tenths/10,H_WHITE);
}
static void front_draw_records(void) {
    static const char *const groups[GROUPS]={"CIRCUITS","CIRCUITS IN REVERSE","SPRINTS","SPRINTS IN REVERSE",
        "DRAG STRIPS","DRAG STRIPS IN REVERSE","DRIFT TRACKS","STATISTICS"};
    static const char *const heads[][2]={{"BEST LAP","DRIFT ATTACK"},{"BEST TIME",""},{"CLUB","PRO"}};
    h_shade(24,104,592,60+18*front_group_size(front_group));
    h_text(54,110,groups[front_group],H_GOLD);
    front_arrow(47,112,-1,0xffcb45);
    front_arrow(60+front_width(groups[front_group]),112,1,0xffcb45);
    h_line(40,128,560,1,0x43617c);
    if(front_group==GROUP_STATS) { front_draw_stats(); return; }
    if(front_group==GROUP_YARDS) {
        h_text(315,110,"1 LAP",H_COOL);
        h_text(425,110,"2 LAPS",H_COOL);
        h_text(541,110,"3 LAPS",H_COOL);
    } else {
        h_text(300,110,heads[front_group>>1][0],H_COOL);
        h_text(430,110,heads[front_group>>1][1],H_COOL);
    }
    int y=134;
    for(unsigned i=0;i<HUB_DISC->courses;i++) {
        const HubCourse *c=HUB_DISC->course+i;
        if(front_group_of(c)!=front_group) continue;
        int index=record_index(c->name), strip=record_strip(c->name), yard=record_yard(c->name);
        h_text(40,y,c->title,i==HUB->course?H_WHITE:H_COOL);
        if(strip>=0) {
            front_time(300,y,*record_run(RECORDS,strip,0));
            front_time(430,y,*record_run(RECORDS,strip,1));
        } else if(yard>=0) {
            for(int laps=1;laps<4;laps++) h_number(244+116*laps+4*(laps==3),y,*record_points(RECORDS,yard,laps),6,H_WHITE);
        }
        else if(index>=0) {
            front_time(300,y,*record_best(RECORDS,index));
            if(index<RECORD_DRIFTS) h_number(500,y,*record_drifts(RECORDS,index),6,H_WHITE);
            if(record_won(RECORDS,index)) h_text(566,y,"WON",H_GOLD);
        }
        y+=18;
    }
    h_text(40,y+6,"WINS",H_COOL);
    h_number(150,y+6,RECORDS->wins,6,H_WHITE);
    h_text(300,y+6,"FINISHES",H_COOL);
    h_number(450,y+6,RECORDS->finishes,6,H_WHITE);
}
static const char *const camera_name[CAMERAS]={"FAR","CLOSE","BUMPER"};
static void front_draw_options(void) {
    static const char *const hint[]={"","","HOW NEAR YOU FOLLOW THE CAR","FOR A GAMEPAD WITH MOTORS","WHAT YOU SEE IN A RACE","MUSIC AND VOLUMES",
                                     "WATCH THEM OR TURN THEM OFF","CHOOSE YOUR KEYS","WHO IS PLAYING?","WHO MADE ALL THIS"};
    front_line(SET_GEARS,"GEARS",option(OPTION_LEVER)?"MANUAL":"AUTOMATIC",0);
    front_line(SET_SPEED,"SPEED",option(OPTION_MILES)?"MPH":"KM/H",0);
    front_line(SET_CAMERA,"CAMERA",camera_name[camera_choice(RECORDS->options)],0);
    front_line(SET_SHAKE,"VIBRATION",option(OPTION_STILL)?"OFF":"ON",0);
    front_line(SET_PAGES,"INSTRUMENTS",0,0);
    front_line(SET_PAGES+1,"SOUND",0,0);
    front_line(SET_PAGES+2,"MOVIES",!movies_here()?"NOT ON THIS DISC":JOB->phase?"IN THE MAIN MENU":0,1);
    front_line(SET_PAGES+3,"CONTROLS",0,0);
    front_line(SET_NAME,JOB->phase?"YOUR NAME":"PLAYERS",player_name,1);
    front_line(SET_CREDITS,"CREDITS",!papers_here()?"NOT ON THIS DISC":JOB->phase?"IN THE MAIN MENU":0,1);
    h_text(46,344,front_row!=SET_GEARS?hint[front_row]:option(OPTION_LEVER)?"SHIFT WITH THE ARROW KEYS":"THE CAR SHIFTS",H_COOL);
}
static void front_draw_show(void) {
    static const char *const label[SEE_ROWS]={"GAUGES","MAP","MIRROR","POSITION","LEADER BOARD","LAP INFO","SPLITS","STYLE POINTS","SPEED BLUR","JUMP CAMERA"};
    static const char *const hint[SEE_ROWS]={"SPEED, GEAR AND NITROUS","WHERE YOU ARE ON THE COURSE","WHO IS BEHIND YOU","YOUR PLACE IN THE RACE",
        "WHO DRIVES WHERE","LAPS, CLOCK AND WAY TO GO","THE GATES ON THE WAY","THEY COUNT EITHER WAY","THE CITY SMEARS AT SPEED",
        "LONG JUMPS IN SLOW MOTION"};
    static const char *const often[JUMPS_CHOICES]={"OFF","RARE","USUAL","OFTEN"};
    for(int i=0;i<SEE_ROWS;i++) front_line(i,label[i],i==SEE_JUMPS?often[jumps_choice(RECORDS->options)]:option(front_seen[i])?"OFF":"ON",0);
    h_text(46,344,hint[front_row],H_COOL);
}
static void front_draw_controls(void) {
    static const char *const action[KEYS]={"THROTTLE","BRAKE","LEFT","RIGHT","NITROUS","BACK TO ROAD","SHIFT UP","SHIFT DOWN",
        "HAND BRAKE","LOOK BACK","CAMERA","INSTRUMENTS"};
    static const char *const key[KEYS]={"W","S","A","D","F","SPACE","RIGHT ARROW","LEFT ARROW","SHIFT","B","C","Q"};
    KeyMap map=own_keys;
    for(int i=0;i<KEYS;i++) front_line(i,action[i],key[key_for(map,i)],0);
    h_shade(392,104,224,92);
    h_text(404,112,"E",H_GOLD);  h_text(434,112,"PAUSE",H_WHITE);
    h_text(404,132,"R",H_GOLD);  h_text(434,132,"START AGAIN",H_WHITE);
    h_text(404,156,"IN DRAG  BACK TO ROAD",H_COOL);
    h_text(404,174,"SHIFTS UP",H_COOL);
}
#include "career_menu.h"
#include "looks_menu.h"
#include "coat_menu.h"
#include "livery_menu.h"
#include "decal_menu.h"
#include "style_menu.h"
#include "songs_menu.h"
#include "movies_menu.h"
#include "prize_menu.h"
#include "papers_menu.h"
#include "players_menu.h"
static void front_draw(void) {
    static const char *const heading[]={"NSFU-BH","RACE","GARAGE","RECORDS","OPTIONS","PARTS","CONTROLS","SOUND","INSTRUMENTS","LOOKS","BODY",
        "VINYLS","DECALS","SONGS","MOVIES","PLAYERS","YOUR NAME","CREDITS","","CAREER","","SHOP","CAREER","PRIZE","RANKINGS","MAGAZINES",""};
    static const short high[]={200,274,266,0,260,284,274,260,260,344,0,300,0,0,0,260,226,0,0,0,0,314,184,0,278,0,0};
    const HubCar *car=HUB_DISC->car+HUB->car;
    int coat=front_page==PAGE_COAT || front_page==PAGE_PRIZE, below=coat || front_page==PAGE_DECALS || (front_page==PAGE_LOOKS && look_part), wide=!high[front_page] && !below;
    front_turns=0;
    if(front_dark() || movie.step) h_line(0,0,640,480,0x080808);
    if(movie.step) return;
    if(front_page==PAGE_COVER) { front_draw_cover(); return; }
    h_slash(20,34,8,34,0x55eafa);
    front_title(44,36,front_page==PAGE_EVENT?career_kind(career_event()):front_page==PAGE_NAME && name_new?"NEW PLAYER":heading[front_page],H_WHITE);
    if(style_here() && (coat || front_page==PAGE_GARAGE || front_page==PAGE_LOOKS || front_page==PAGE_SHOP)) {
        h_shade(200,44,102,26);
        style_draw_stars(206,48,style_shine());
    }
    front_top=front_page==PAGE_EVENT?216:122;
    front_pitch=front_page==PAGE_SHOP || front_page==PAGE_CONTROLS?21:front_page==PAGE_VINYLS || front_page==PAGE_RACE?26:front_page==PAGE_GARAGE?27:front_page==PAGE_SHOW || front_page==PAGE_OPTIONS || front_page==PAGE_PLAYERS?22:30;
    h_slash(36,76,wide?560:262,3,0x2d7f9c);
    if(!wide && !below) h_shade(20,front_page==PAGE_LOOKS?84:104,290,high[front_page]+(front_page==PAGE_MAIN && !front_first()?30:0));
    if(front_page==PAGE_MAIN) {
        int first=front_first();
        for(int i=first;i<5;i++) front_line(i-first,heading[front_pages[i]],0,0);
        h_text(46,282-30*first,HUB_DISC->course[HUB->course].title,H_COOL);
    } else if(front_page>=PAGE_CAREER) career_draw();
    else if(front_page==PAGE_RACE) front_draw_race();
    else if(front_page==PAGE_GARAGE) front_draw_garage();
    else if(front_page==PAGE_PARTS) front_draw_parts();
    else if(front_page==PAGE_RECORDS) front_draw_records();
    else if(front_page==PAGE_OPTIONS) front_draw_options();
    else if(front_page==PAGE_SHOW) front_draw_show();
    else if(front_page==PAGE_LOOKS) front_draw_looks();
    else if(front_page==PAGE_COAT) front_draw_coats();
    else if(front_page==PAGE_VINYLS) front_draw_liveries();
    else if(front_page==PAGE_DECALS) front_draw_decals();
    else if(front_page==PAGE_SOUND) front_draw_sound();
    else if(front_page==PAGE_SONGS) front_draw_songs();
    else if(front_page==PAGE_MOVIES) front_draw_movies();
    else if(front_page==PAGE_PLAYERS) front_draw_players();
    else if(front_page==PAGE_NAME) front_draw_name();
    else if(front_page==PAGE_CREDITS) front_draw_credits();
    else front_draw_controls();
    if(front_page<PAGE_GARAGE) {
        h_text(596-front_width(car->name),418,car->name,H_WHITE);
        h_text(596-front_width(front_levels[HUB->tune]),436,front_levels[HUB->tune],H_COOL);
    }
    h_text(46,436,front_page==PAGE_MAIN || front_page==PAGE_CAREER?"W/S PICK   SPACE OPEN":
           front_page==PAGE_LOOKS?"WASD PICK   SPACE KEEP   E BACK":
           front_page==PAGE_PRIZE?"W/S PICK   SPACE KEEP   E BACK":
           front_page==PAGE_SONGS || front_page==PAGE_MOVIES?"W/S PICK   A/D CHANGE   SPACE PLAY   E BACK":
           front_page==PAGE_PLAYERS?"W/S PICK   A/D CHANGE   SPACE OK   E BACK":
           front_page==PAGE_NAME?"WASD PICK   SPACE TYPE   E DONE":
           front_page==PAGE_CREDITS?"W/S FASTER   E BACK":
           front_page==PAGE_RANKS?"A/D CHANGE   SPACE YOUR NAME   E BACK":
           front_page==PAGE_ISSUES?cover_here(front_row)?"W/S PICK   SPACE OPEN   E BACK":"W/S PICK   E BACK":
           !wide || front_page==PAGE_EVENT?"W/S PICK   A/D CHANGE   E BACK":
           "A/D CHANGE   E BACK",H_COOL);
    if(HUB->error) {
        h_text(46,410,"DISC ERROR",H_HOT);
        h_char(160,410,'0'+HUB->error%10,H_HOT);
    }
    if(HUB->mesh_car==HUB->car) front_empty=0;
    if(front_launch || front_empty) {
        h_line(20,352,290,34,0x071526);
        h_line(20,352,290,3,0xffcb45);
        h_text(36,363,"LOADING",H_GOLD);
        h_text(122,363,front_launch==LAUNCH_PLAYER?player_coming():HUB->other || front_empty?player_name:HUB_DISC->course[front_pick].title,
               H_WHITE);
    }
    song_draw();
}
static void front_draw_pause(void) {
    static const char *const label[PAUSE_ROWS]={"RESUME","START AGAIN","OPTIONS","MAIN MENU"}, *const key[PAUSE_ROWS]={"E","R","",""};
    if(front_page!=PAGE_PAUSE) { front_draw(); return; }
    h_line(204,84,232,150,0x071526);
    h_line(204,84,232,3,0x55eafa);
    h_text(220,96,"PAUSED",H_WHITE);
    h_text(420-front_width(CAR_NAME),96,CAR_NAME,H_COOL);
    h_line(216,117,208,1,0x28455f);
    for(int i=0;i<PAUSE_ROWS;i++) {
        int on=i==front_row, y=128+22*i, sure=on && career_sure;
        if(on) {
            h_slash(210,y-3,218,21,0x123f58);
            h_slash(206,y-3,5,21,0x55eafa);
        }
        h_text(222,y,sure?"PRESS SPACE AGAIN":i==PAUSE_LEAVE && career_live()?"LEAVE THE EVENT":label[i],sure?H_HOT:on?H_WHITE:H_COOL);
        if(!sure) h_text(410,y,key[i],H_GOLD);
    }
    h_text(222,218,"W/S PICK   SPACE OPEN",H_COOL);
}
/* Below the results of every event. */
static void front_draw_exit(void) {
    h_line(220,262,200,24,0x071526);
    h_text(236,266,"SPACE",H_GOLD);
    h_text(306,266,style_waits()?"STYLE POINTS":"MAIN MENU",H_WHITE);
    if(!paper_beaten) return;
    h_line(220,290,200,24,0x071526);
    h_text(230,294,"TRACK RECORD BEATEN",H_GOLD);
}
