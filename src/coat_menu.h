/* SPDX-License-Identifier: Apache-2.0
 * The page with the parts of the car's body: ten kinds of them and the wide
 * bodies, each with a row of choices. The car wears the one on display, and
 * the plate of the showroom turns to where one sees it best. In the career a
 * part costs money the first time, and nobody sells the prizes. Part of front.h. */
#pragma once

enum { COAT_ROWS=COAT_KINDS };           /* The body itself has the last row. */
_Static_assert(COAT_KINDS==BLOCKS && COAT_KINDS==HUB_KINDS && 32*COAT_OWNED>=HUB_SHAPES_MOST,"the kinds of parts differ");
static const char *const coat_name[COAT_ROWS]={"FRONT BUMPER","REAR BUMPER","SIDE SKIRTS","HOOD","ROOF SCOOP","SPOILER",
    "HEADLIGHTS","TAILLIGHTS","RIMS","EXHAUST","WIDE BODY"};

static int coat_here(void) { return HUB_DISC->car[HUB->car].shapes.sectors!=0; }
static int coat_listed(void) { return HUB->shapes_car==HUB->car; }
static int coat_kind(void) { return front_row+1<COAT_ROWS?front_row+1:BLOCK_BODY; }
/* The bit of a part among those that belong to the player. */
static unsigned coat_bit(int kind,int number) {
    return coat_place(SHAPES->first,&SHAPES->shape[0].level,sizeof(SHAPES->shape[0]),kind,(unsigned)number);
}
static volatile uint32_t *coat_kept(void) { return career_live()?RECORDS->shell.worn:RECORDS->coat[HUB->car]; }
/* Show the car in what it has, without the part under the cursor. In the career only one car has any. */
static void coat_dress(void) {
    int none=career_live() && HUB->car+1!=career_ride(CAREER,SAVE);
    for(int i=0;i<2;i++) coat_view[i]=none?0:coat_kept()[i];
    if(front_page==PAGE_PRIZE) prize_dress();
}
static void coat_open(void) {
    front_page=PAGE_COAT;
    front_row=0;
}
/* Another car in the career. */
static void coat_trade(void) {
    if(coat_here()) coat_move(&RECORDS->shell,EXTRAS->prizes.gained,SHAPES->first,&SHAPES->shape[0].level,sizeof(SHAPES->shape[0]));
    else coat_strip(&RECORDS->shell);
}
static void front_coats(int down) {
    int kind=coat_kind(), step=front_change(down), number=front_part(kind);
    if(!coat_listed() || front_under(kind)) return;
    if(step) {
        HUB->error=0;
        number=front_wrap(number+step,front_kinds(kind));
        coat_dress();
        coat_set(coat_view,kind,(unsigned)number);
    }
    if(!career_live()) {
        if(step) coat_set(coat_kept(),kind,(unsigned)number);
    } else if(down&512) {
        int level=SHAPES->shape[SHAPES->first[kind]+number].level;
        if(career_coat_buy(CAREER,SAVE,&RECORDS->shell,kind,(unsigned)number,coat_bit(kind,number),level)==CAREER_FINE) unsaved=1;
    }
}

/* ------------------------------------------------------------- drawing --- */

static void front_draw_coats(void) {
    int kind=coat_kind(), number=front_part(kind), count=front_kinds(kind), live=career_live();
    h_shade(392,32,224,live?46:26);
    h_text(404,36,HUB_DISC->car[HUB->car].name,H_WHITE);
    if(live) {
        h_text(404,56,"CASH",H_COOL);
        career_money(606,56,SAVE->cash,H_GOLD);
    }
    h_shade(20,352,600,74);
    h_slash(30,376,226,25,0x123f58);
    h_slash(24,376,5,25,0x55eafa);
    for(int i=-1;i<2;i++) h_text(46,381+22*i,coat_name[front_wrap(front_row+i,COAT_ROWS)],i?H_COOL:H_WHITE);
    if(!coat_listed()) return;
    if(front_under(kind)) {
        h_text(292,359,"PART OF THE WIDE BODY",H_WHITE);
        h_text(292,381,"TAKE THAT OFF FIRST",H_COOL);
        return;
    }
    const unsigned row=SHAPES->first[kind]+(unsigned)number;
    int level=SHAPES->shape[row].level, brand=SHAPES->shape[row].brand;
    const char *name=number?SHAPES->brand[brand]:SHAPES->shape[row].lba?"STOCK":"NONE";
    if(!*name) name=kind==BLOCK_BODY?"WIDE BODY":"STYLE";
    h_text(292,359,name,H_WHITE);
    if(number && kind!=BLOCK_BODY) h_text(304+front_width(name),359,level==COAT_PRIZE?"UNIQUE":front_levels[level],H_COOL);
    if(count>1) {
        int digits=count>100?3:count>10?2:1, slash=580-10*digits;
        front_arrow(286,361,-1,0xffcb45);
        front_arrow(600,361,1,0xffcb45);
        h_number(slash,359,(unsigned)number,number>99?3:number>9?2:1,H_WHITE);
        h_char(slash,359,'/',H_COOL);
        h_number(594,359,(unsigned)count-1,digits,H_COOL);
        /* Where the part is in its row. */
        int wide=bound(314*inverse[count]>>16,4,314), at=(314-wide)*number*inverse[count-1]>>16;
        h_line(286,385,314,3,0x24384f);
        h_line(286+at,384,wide,5,0x55eafa);
    } else h_text(292,381,"NOTHING ELSE FITS",H_COOL);
    if(!live || (unsigned)number==coat_get(coat_kept(),kind)) { h_text(292,403,"ON YOUR CAR",H_COOL); return; }
    const unsigned place=coat_bit(kind,number), price=career_coat_cost(CAREER,&RECORDS->shell,kind,place,level);
    int locked=!career_coat_free(CAREER,SAVE,kind,level) && !coat_owned(&RECORDS->shell,place), poor=price>SAVE->cash, prize=level==COAT_PRIZE;
    h_text(292,403,locked?prize?"A PRIZE":"LOCKED":poor?"TOO EXPENSIVE":price?"SPACE BUYS":"SPACE FITS IT",locked || poor?H_HOT:H_GOLD);
    if(locked) h_text(600-front_width(prize?"NOT FOR SALE":"WIN MORE EVENTS"),403,prize?"NOT FOR SALE":"WIN MORE EVENTS",H_COOL);
    else if(price) career_money(600,403,price,poor?H_HOT:H_GOLD);
}
