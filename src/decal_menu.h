/* SPDX-License-Identifier: Apache-2.0
 * The page with the stickers of makers: a zone of the car, how many places it
 * has there, one of these places, a maker, and its white or its black sticker.
 * What the player picks stays on the car at once. An empty place shows a
 * frame. In the career some zones are locked, and there the page only shows
 * how a sticker would look. Part of front.h. */
#pragma once

enum { DECAL_ZONE, DECAL_LAYOUT, DECAL_PLACE, DECAL_MAKER, DECAL_COLOR, DECAL_ROWS };
enum { DECAL_TOP=359, DECAL_PITCH=22, DECAL_ASIDE=300 };
static int decal_zone, decal_spot;       /* Where the player is. */
static unsigned decal_new;               /* What the player tries there, as in the save. */
static unsigned decal_black;             /* The color for the next maker. */
static const char *const decal_name[ZONES]={"WINDSHIELD","REAR WINDOW","LEFT DOOR","RIGHT DOOR","LEFT PANEL","RIGHT PANEL","HOOD"};
/* The side of the car and the camera of room.h for each of them. */
static const struct { uint16_t side, camera; } decal_shot[ZONES]={
    {36500,ROOM_ABOVE},{5000,ROOM_ABOVE},{51836,ROOM_CLOSE},{13700,ROOM_CLOSE},{55036,ROOM_CLOSE},{10500,ROOM_CLOSE},{37300,ROOM_ABOVE}};

static int decal_here(void) { return livery_here() && sticker_makers(); }
static int decal_camera(void) { return decal_shot[decal_zone].camera; }
static int decal_side(void) { return decal_shot[decal_zone].side; }
static volatile unsigned *decal_kept(void) { return career_live()?EXTRAS->own_sticker:EXTRAS->sticker[HUB->car]; }
/* Whether the car has places there. A zone with two layouts can lack one of them. */
static int decal_fits(int zone,int layout) {
    int place=sticker_place(zone,layout,0,front_part(BLOCK_BODY)), count=sticker_zone[zone].count[layout];
    if(zone<STICKER_ON_PAINT) return !layout && VINYLS->pane[zone];
    return VINYLS->stickers && VINYLS->first[place+count]>VINYLS->first[place];
}
static int decal_layout(void) {
    int layout=sticker_layout(decal_kept(),decal_zone);
    return decal_fits(decal_zone,layout)?layout:!layout;
}
static int decal_count(void) { return sticker_zone[decal_zone].count[decal_layout()]; }
static int decal_byte(void) { return sticker_zone[decal_zone].byte+decal_spot; }
static int decal_free(void) {
    return !career_live() || decal_zone<STICKER_ON_PAINT || career_zone_free(CAREER,SAVE,decal_zone==ZONE_HOOD);
}
/* A hood of another shape has no place for any. */
static int decal_bare(void) { return decal_zone==ZONE_HOOD && coat_get(coat_view,BLOCK_HOOD); }
/* Go to a place of the zone. */
static void decal_go(int spot) {
    decal_spot=spot;
    decal_new=sticker_get(decal_kept(),decal_byte());
    if(sticker_real(decal_new)) decal_black=decal_new&STICKER_BLACK;
}
static void decal_open(void) {
    front_page=PAGE_DECALS;
    front_row=DECAL_ZONE;
    decal_zone=0;
    decal_go(0);
}
/* Show it on the car, with the sticker that the player tries. */
static void decal_dress(void) {
    unsigned value=decal_new;
    if(!livery_listed()) return;
    if(!sticker_real(value) && (decal_zone!=ZONE_REAR || value==STICKER_NONE)) value=STICKER_MARK;
    sticker_arrange(sticker_view,decal_zone,decal_layout());
    sticker_set(sticker_view,decal_byte(),value);
}

/* The choices in their order: none, on the rear window what the car comes with, and the makers. */
static int decal_first(void) { return 1+(decal_zone==ZONE_REAR); }
static int decal_choice(void) {
    unsigned maker=decal_new&127;
    return sticker_real(decal_new)?decal_first()+(int)maker-1:maker?0:decal_first()-1;
}
/* In the career, some makers only sell to the owner of one of their cars until it is over. */
static int decal_offered(int choice) {
    int maker=choice-decal_first();
    if(maker<0 || !career_live()) return 1;
    return (MAKERS->maker[maker].cars&(MAKER_OFFERED|1u<<HUB->car)) || career_won(SAVE,CAREER->final);
}
static void decal_try(unsigned value) {
    decal_new=value;
    HUB->error=0;
    if(!decal_free()) return;
    sticker_set(decal_kept(),decal_byte(),value);
    sticker_arrange(decal_kept(),decal_zone,decal_layout());
}
static void decal_pick(int step) {
    int first=decal_first(), choice=decal_choice();
    do choice=front_wrap(choice+step,first+(int)sticker_makers()); while(!decal_offered(choice));
    decal_try(choice>=first?(unsigned)(choice-first+1)|decal_black:!choice && first>1?STICKER_NONE:0);
}
/* The next zone that the car has. */
static void decal_turn(int step) {
    int zone=decal_zone;
    do decal_zone=front_wrap(decal_zone+step,ZONES); while(decal_zone!=zone && !decal_fits(decal_zone,0) && !decal_fits(decal_zone,1));
    decal_go(0);
}
static int decal_some(void) { return decal_fits(decal_zone,0) || decal_fits(decal_zone,1); }
/* Zero when the player leaves the page. */
static int front_decals(int down) {
    int step=front_change(down);
    if(down&64) return 0;
    if(!livery_listed()) return 1;
    if(!decal_some()) decal_turn(1);
    if(!decal_some()) return 1;
    if(down&3) {
        front_row=front_wrap(front_row+((down&2)?1:-1),DECAL_ROWS);
        decal_go(decal_spot); /* Without what was only on show. */
        return 1;
    }
    if(!step && down&512) step=1;
    if(!step) return 1;
    if(front_row==DECAL_ZONE) decal_turn(step);
    else if(front_row==DECAL_LAYOUT) {
        if(!decal_free() || !decal_fits(decal_zone,0) || !decal_fits(decal_zone,1)) return 1;
        sticker_arrange(decal_kept(),decal_zone,!decal_layout());
        decal_go(0);
    } else if(front_row==DECAL_PLACE) decal_go(front_wrap(decal_spot+step,decal_count()));
    else if(front_row==DECAL_MAKER) decal_pick(step);
    else {
        decal_black^=STICKER_BLACK;
        if(sticker_real(decal_new)) decal_try(decal_new^STICKER_BLACK);
    }
    return 1;
}

/* ------------------------------------------------------------- drawing --- */

/* Three rows stand on the left and two on the right. */
static void decal_line(int row,const char *value,int fixed) {
    static const char *const label[DECAL_ROWS]={"ZONE","PLACES","PLACE","MAKER","COLOR"};
    int aside=row>=DECAL_MAKER;
    front_left=aside?DECAL_ASIDE:0;
    front_top=DECAL_TOP-(aside?DECAL_MAKER*DECAL_PITCH:0);
    front_line(row,label[row],value,fixed);
    front_left=0;
}
static void front_draw_decals(void) {
    static const char *const places[2][3]={{"1","2 SMALL","1 LARGE"},{"6","8 SMALL","4 LARGE"}};
    h_shade(392,32,224,26);
    h_text(404,36,HUB_DISC->car[HUB->car].name,H_WHITE);
    h_shade(20,352,600,74);
    if(!livery_listed()) return;
    if(!decal_some()) { h_text(46,381,"THIS CAR HAS NO PLACES FOR THEM",H_COOL); return; }
    int layout=decal_layout(), both=decal_fits(decal_zone,!layout), real=sticker_real(decal_new), free=decal_free();
    int many=sticker_zone[decal_zone].count[0]>1, bare=decal_bare();
    front_pitch=DECAL_PITCH;
    decal_line(DECAL_ZONE,decal_name[decal_zone],0);
    decal_line(DECAL_LAYOUT,places[many][decal_zone<ZONE_LEFT_PANEL?0:layout?1:2],!both || !free);
    decal_line(DECAL_PLACE,vinyl_count((unsigned)decal_spot+1,(unsigned)decal_count()),decal_count()<2);
    decal_line(DECAL_MAKER,real?MAKERS->maker[(decal_new&127)-1].name:decal_zone==ZONE_REAR && !decal_new?"STOCK":"NONE",0);
    decal_line(DECAL_COLOR,decal_black?"BLACK":"WHITE",0);
    h_text(346,403,bare?"ONLY THE STOCK HOOD TAKES ANY":!free?"LOCKED":real?"ON YOUR CAR":"PICK A MAKER",
           bare || !free?H_HOT:H_COOL);
    if(!free && !bare) h_text(600-front_width("WIN MORE EVENTS"),403,"WIN MORE EVENTS",H_COOL);
}
