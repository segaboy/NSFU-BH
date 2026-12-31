/* SPDX-License-Identifier: Apache-2.0
 * The page with the prizes of a career event: unique parts, which no shop has.
 * The player keeps one of them. The car in the showroom wears the one under
 * the cursor. Part of front.h. */
#pragma once

/* A choice: its bit in CareerPrizes, its number among the parts of its kind on the car, and its place among the unique
 * ones. That one is zero if there is no other one. */
typedef struct { int what, number, place; } Prize;

static uint32_t prize_all(void) { return career_prizes(CAREER->event+prize_event); }
/* Parts that one cannot see stand in a list beside the car, like those of the garage. */
static int prize_aside(void) { return !(prize_all()&~(((1u<<PARTS)-1)<<PRIZE_PART)); }
/* The choice in a row, and how many there are. The unique parts of the body depend on the car, and it may have none. */
static int prize_find(int row,Prize *p) {
    const uint32_t all=prize_all();
    int count=0;
    p->what=p->number=p->place=0;
    for(int what=0;what<32;what++) {
        const int body=what<COAT_KINDS, first=count;
        if(!(all>>what&1) || (body && !coat_here())) continue;
        for(int i=0;i<(body?front_kinds(what):1);i++) {
            if(body && (SHAPES->shape[SHAPES->first[what]+i].level!=COAT_PRIZE || coat_owned(&RECORDS->shell,coat_bit(what,i)))) continue;
            if(count++==row) { p->what=what; p->number=i; p->place=count-first; }
        }
        if(count==first+1 && row==first) p->place=0;
    }
    return count;
}
/* The list of the car's parts is in memory. */
static int prize_ready(void) { return !coat_here() || coat_listed(); }
static int prize_count(void) {
    Prize p;
    return prize_ready()?prize_find(front_row,&p):0;
}
/* The one under the cursor. Without any this is a part of no kind. */
static Prize prize_picked(void) {
    Prize p;
    if(!prize_ready() || !prize_find(front_row,&p)) p.what=p.number=-1;
    return p;
}
/* Put it on the car. */
static void prize_dress(void) {
    Prize p=prize_picked();
    career_mix=career_worn();
    if(p.what>=PRIZE_PART && p.what<PRIZE_VINYLS) career_mix|=1u<<(PART_UNIQUE+p.what-PRIZE_PART);
    if(p.what<0 || p.what>=COAT_KINDS) return;
    if(p.what && p.what<=BLOCK_SKIRTS) coat_set(coat_view,BLOCK_BODY,0); /* It would lie under a wide body. */
    coat_set(coat_view,p.what,(unsigned)p.number);
}
/* The vinyls come one after the other, each for three seconds. */
static void prize_paint(void) {
    static int clock, shown;
    int count=livery_listed()?VINYLS->count:0, left=count;
    if(prize_picked().what!=PRIZE_VINYLS || !count) { clock=shown=0; return; }
    if(++clock==90) { clock=0; ++shown; }
    for(;left && (shown>=count || VINYLS->vinyl[shown].unlock!=VINYL_PRIZE);left--) if(++shown>=count) shown=0;
    if(left) livery_view[0]=1u<<10|0u<<17|2u<<24|VINYLS->vinyl[shown].number;
}
/* Where one sees it best, as a row of the page for the body. */
static int prize_shot(void) {
    int what=prize_picked().what;
    return what>0 && what<COAT_KINDS?what-1:COAT_ROWS-1;
}
static void prize_take(void) {
    Prize p=prize_picked();
    if(!prize_ready()) return;
    if(p.what>=0 && p.what<COAT_KINDS) {
        if(p.what && p.what<=BLOCK_SKIRTS) coat_set(RECORDS->shell.worn,BLOCK_BODY,0);
        coat_wear(&RECORDS->shell,p.what,(unsigned)p.number,coat_bit(p.what,p.number),COAT_PRIZE);
    }
    /* If this car has no such part, the next one gets its own. */
    career_take(CAREER,&EXTRAS->prizes,prize_event,p.what<0?prize_all():1u<<p.what);
    career_open_page();
}

/* ------------------------------------------------------------- drawing --- */

static const char *prize_name(int what) {
    return what<COAT_KINDS?coat_name[what?what-1:COAT_ROWS-1]:what<PRIZE_VINYLS?front_parts[what-PRIZE_PART]:"NEW VINYLS";
}
/* The names of all prizes of an event, in lines that end before right. Returns the place of the next line. */
static int prize_list(int x,int y,int right,uint32_t all,unsigned ink) {
    int at=x;
    for(int what=0;what<32;what++) {
        if(!(all>>what&1)) continue;
        const char *name=prize_name(what);
        int wide=front_width(name);
        if(at>x && at+wide>right) { at=x; y+=18; }
        h_text(at,y,name,ink);
        at+=wide+14;
    }
    return y+18;
}
static void prize_draw_list(int count) {
    int y=front_top+front_pitch*count;
    h_shade(20,112,290,y-60);
    for(int i=0;i<count;i++) {
        Prize p;
        prize_find(i,&p);
        front_line(i,prize_name(p.what),front_tuned(career_mix|1u<<(PART_UNIQUE+p.what-PRIZE_PART),p.what-PRIZE_PART),1);
    }
    /* Without a bottle from the shop there is no nitrous at all. */
    int empty=prize_picked().what==PRIZE_PART+PART_NITROUS && !part_level(career_mix,PART_NITROUS);
    h_text(46,y,empty?"YOU STILL NEED A BOTTLE":"ADDS TO ANY LEVEL OF YOURS",H_COOL);
    h_text(46,y+22,"SPACE KEEPS IT",H_GOLD);
    if(count>1) h_text(280-front_width("PICK ONE"),y+22,"PICK ONE",H_COOL);
    front_draw_facts();
}
static void front_draw_prizes(void) {
    const CareerEvent *e=CAREER->event+prize_event;
    Prize p;
    int count=prize_ready()?prize_find(front_row,&p):-1;
    h_shade(36,84,front_width(e->title)+20,22);
    h_text(46,88,e->title,H_GOLD);
    if(prize_aside()) { prize_draw_list(count); return; }
    h_shade(392,32,224,26);
    h_text(404,36,HUB_DISC->car[HUB->car].name,H_WHITE);
    h_shade(20,352,600,74);
    if(count<0) return;
    if(!count) {
        h_text(46,359,"YOUR CAR HAS NO SUCH PART",H_WHITE);
        h_text(46,381,"THE NEXT ONE BRINGS ITS OWN IF THERE IS ONE",H_COOL);
        h_text(46,403,"SPACE GOES ON",H_GOLD);
        return;
    }
    h_slash(30,376,246,25,0x123f58);
    h_slash(24,376,5,25,0x55eafa);
    for(int i=-1;i<2;i++) {
        Prize other;
        int y=381+22*i;
        unsigned ink=i?H_COOL:H_WHITE;
        if(i && count<3 && (i<0?!front_row:front_row+1==count)) continue; /* Two of them do not come twice. */
        prize_find(front_wrap(front_row+i,count),&other);
        h_text(46,y,prize_name(other.what),ink);
        if(other.place) h_number(66+front_width(prize_name(other.what))+10*(other.place>9),y,(unsigned)other.place,1+(other.place>9),ink);
    }
    const int body=p.what<COAT_KINDS, paint=p.what==PRIZE_VINYLS, digits=1+(count>9);
    const char *maker=body?SHAPES->brand[SHAPES->shape[SHAPES->first[p.what]+p.number].brand]:"";
    h_text(312,359,maker,H_WHITE);
    h_text(312+(*maker?front_width(maker)+12:0),359,"UNIQUE",*maker?H_COOL:H_WHITE);
    h_text(312,381,body?"NOBODY SELLS IT":paint?"NOBODY SELLS THEM":"ADDS TO ANY LEVEL OF YOURS",H_COOL);
    h_text(312,403,paint?"SPACE KEEPS THEM":"SPACE KEEPS IT",H_GOLD);
    if(count<2) return;
    h_number(596,359,(unsigned)count,digits,H_COOL);
    h_char(586-10*digits,359,'/',H_COOL);
    h_number(584-10*digits,359,(unsigned)front_row+1,front_row>8?2:1,H_WHITE);
    h_text(596-front_width("PICK ONE"),403,"PICK ONE",H_COOL);
}
