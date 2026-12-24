/* SPDX-License-Identifier: Apache-2.0
 * The page with every paint, window tint and neon light of the disc. The car
 * wears the one under the cursor, and Space keeps it. In the career that may
 * cost money. Part of front.h. */
#pragma once
_Static_assert(HUB_CAREER+((sizeof(CareerTable)+2047)&~2047u)<=HUB_LOOKS &&
               HUB_LOOKS+((sizeof(LookTable)+2047)&~2047u)<=HUB_SHAPES,"the tables of the disc share memory");
enum { LOOK_COLUMNS=10 };
static int look_column;                  /* The cursor's row is front_row. */

static int look_here(void) { return HUB_DISC->looks.sectors && LOOKS->magic==LOOK_MAGIC; }
static volatile unsigned *look_kept(void) {
    return career_live()?(volatile unsigned *)&RECORDS->dress.worn:RECORDS->look+HUB->car;
}
/* Paint one is the first of the disc. Before it come the four of every race program. */
static void look_wear(unsigned look) {
    unsigned paint=look_get(look,LOOK_PAINT);
    look_worn=look;
    JOB->style=paint?LOOK_BASIC-1+(int)paint:(int)RECORDS->paint;
}
static void look_dress(void) { look_wear(look_here()?look_check(LOOKS,*look_kept()):0); }

/* ------------------------------------------------------------- the grid -- */

/* Windows can stay clear and the light can stay off. Those groups begin with that. */
static int look_cells(int group) { return LOOKS->count[group]+(group>=LOOK_WINDOWS && LOOKS->count[group]); }
static int look_lines(int group) { return (look_cells(group)+LOOK_COLUMNS-1)/LOOK_COLUMNS; }
static int look_rows(void) {
    int rows=0;
    for(int g=0;g<LOOK_GROUPS;g++) rows+=look_lines(g);
    return rows;
}
typedef struct { int group, cell, field, number, level; } LookSpot;
static LookSpot look_spot(int row,int column) {
    LookSpot s={0,0,LOOK_PAINT,0,0};
    int before=0;
    while(row>=look_lines(s.group)) {
        row-=look_lines(s.group);
        if(s.group<LOOK_WINDOWS) before+=LOOKS->count[s.group];
        ++s.group;
    }
    s.cell=bound(row*LOOK_COLUMNS+column,0,look_cells(s.group)-1);
    if(s.group<LOOK_WINDOWS) {
        s.number=before+s.cell+1;
        s.level=LOOKS->paint[s.number-1].level;
    } else {
        s.number=s.cell;
        s.field=s.group==LOOK_WINDOWS?LOOK_TINT:LOOK_NEON;
        if(s.number) s.level=s.field==LOOK_TINT?LOOKS->tint[s.number-1].level:LOOKS->neon[s.number-1].level;
    }
    return s;
}
static LookSpot look_cursor(void) { return look_spot(front_row,look_column); }
/* Put the cursor on what the car wears. */
static void look_open(void) {
    int paint=(int)look_get(look_check(LOOKS,*look_kept()),LOOK_PAINT)-1, row=0;
    for(int g=0;g<LOOK_WINDOWS && paint>=LOOKS->count[g];g++) {
        paint-=LOOKS->count[g];
        row+=look_lines(g);
    }
    if(paint<0) paint=0;
    front_page=PAGE_LOOKS;
    front_row=row;
    while(paint>=LOOK_COLUMNS) { paint-=LOOK_COLUMNS; ++front_row; }
    look_column=paint;
}
static int look_locked(const LookSpot *s) { return career_live() && !career_look_free(CAREER,SAVE,s->field,s->level); }
static unsigned look_price(const LookSpot *s) {
    return career_live()?career_look_cost(CAREER,&RECORDS->dress,s->field,(unsigned)s->number,s->level):0;
}

/* A key that is held moves on after a while. */
static int look_repeat(int down) {
    static int held;
    int keys=JOB->keys&15;
    held=keys && !down?held+1:0;
    if(held<12) return down;
    held-=3;
    return keys;
}
static void front_looks(int down) {
    int step=front_change(down);
    if(step) {
        /* On along the row, and at its end into the next one. */
        look_column=look_cursor().cell%LOOK_COLUMNS+step;
        LookSpot s=look_spot(front_row,LOOK_COLUMNS-1);
        if(look_column<0) {
            front_row=front_wrap(front_row-1,look_rows());
            look_column=LOOK_COLUMNS-1;
        } else if(look_column>s.cell%LOOK_COLUMNS) {
            front_row=front_wrap(front_row+1,look_rows());
            look_column=0;
        }
    }
    LookSpot s=look_cursor();
    unsigned look=look_set(look_check(LOOKS,*look_kept()),s.field,(unsigned)s.number);
    if((down&512) && (!career_live() ||
                      career_look_buy(CAREER,SAVE,&RECORDS->dress,s.field,(unsigned)s.number,s.level)==CAREER_FINE)) {
        *look_kept()=look;
        unsaved=1;
    }
    look_wear(look);
}

/* ------------------------------------------------------------- drawing --- */

static unsigned look_color(const LookSpot *s) {
    const uint8_t *c=s->field==LOOK_PAINT?LOOKS->paint[s->number-1].facing:!s->number?0:
                     s->field==LOOK_TINT?LOOKS->tint[s->number-1].glass:LOOKS->neon[s->number-1].light;
    unsigned rgb=c?(unsigned)c[0]<<16|(unsigned)c[1]<<8|c[2]:0x101c2c;
    return look_locked(s)?rgb>>2&0x3f3f3f:rgb;
}
static void front_draw_looks(void) {
    static const char *const groups[]={"GLOSS","METALLIC","PEARL","WINDOWS","NEON"};
    unsigned worn=look_check(LOOKS,*look_kept());
    LookSpot here=look_cursor();
    int y=90, row=0;
    for(int g=0;g<LOOK_GROUPS;g++) {
        if(!look_cells(g)) continue;
        h_text(36,y,groups[g],g==here.group?H_WHITE:H_COOL);
        y+=17;
        for(int i=0;i<look_lines(g);i++,row++,y+=14) {
            int last=look_spot(row,LOOK_COLUMNS-1).cell%LOOK_COLUMNS;
            for(int column=0;column<=last;column++) {
                LookSpot s=look_spot(row,column);
                int x=36+26*column;
                if(s.group==here.group && s.cell==here.cell) h_line(x-2,y-2,28,16,0xffffff);
                h_line(x,y,24,12,look_color(&s));
                if(!s.number) h_line(x+7,y+5,10,2,0x7f97ad);
                if((unsigned)s.number==look_get(worn,s.field)) {
                    h_line(x+9,y+3,6,6,0x02091a);
                    h_line(x+10,y+4,4,4,0xffffff);
                }
            }
        }
        y+=2;
    }
    unsigned price=look_price(&here);
    int locked=look_locked(&here), on=(unsigned)here.number==look_get(worn,here.field);
    h_shade(392,32,224,career_live()?66:46);
    h_text(404,36,here.field==LOOK_PAINT?groups[here.group]:here.field==LOOK_TINT?"WINDOW TINT":"NEON LIGHT",H_WHITE);
    if(here.number) h_number(606,36,(unsigned)here.cell+(here.field==LOOK_PAINT),here.cell>8?2:1,H_WHITE);
    else h_text(606-front_width("NONE"),36,"NONE",H_WHITE);
    h_text(404,56,locked?"LOCKED":on?"ON YOUR CAR":price>SAVE->cash && price?"TOO EXPENSIVE":price?"SPACE BUYS":"SPACE KEEPS IT",
           locked || (price && !on && price>SAVE->cash)?H_HOT:on?H_WHITE:H_GOLD);
    if(career_live()) {
        if(price && !on) career_money(606,56,price,H_GOLD);
        h_text(404,76,"CASH",H_COOL);
        career_money(606,76,SAVE->cash,H_WHITE);
    }
}
