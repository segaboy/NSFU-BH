/* SPDX-License-Identifier: Apache-2.0
 * The page with every paint, window tint and neon light of the disc, and with
 * the accents, which are the colors of single parts. Its first row picks what
 * they are for. The car wears the one under the cursor, and Space keeps it.
 * In the career that may cost money. Part of front.h. */
#pragma once
_Static_assert(HUB_CAREER+((sizeof(CareerTable)+2047)&~2047u)<=HUB_LOOKS &&
               HUB_LOOKS+((sizeof(LookTable)+2047)&~2047u)<=HUB_SHAPES,"the tables of the disc share memory");
enum { LOOK_COLUMNS=10, ACCENT_COLUMNS=22, LOOK_ACCENT=LOOK_FIELDS }; /* The last one is the field of an accent. */
static int look_column;                  /* The cursor's row is front_row. The first one picks look_part. */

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
static volatile unsigned *accent_kept(void) { return career_live()?&EXTRAS->own_accent:EXTRAS->accent+HUB->car; }
/* Whether the car has a part of that kind that takes a paint. As in the original, none does that it came with. */
static int accent_fits(int part) {
    static const uint8_t kind[ACCENT_BRAKES]={BLOCK_SPOILER,BLOCK_RIMS,BLOCK_EXHAUST};
    return part==ACCENT_BRAKES?rims_brakes()!=0:coat_get(coat_view,kind[part])!=0;
}
static void accent_wear(unsigned word) {
    for(int part=0;part<ACCENTS;part++) if(!accent_fits(part)) word=accent_set(word,part,0);
    accent_worn=word;
}
static void accent_dress(void) { accent_wear(look_here()?accent_check(LOOKS,*accent_kept()):0); }

/* ------------------------------------------------------------- the grid -- */

/* Windows can stay clear and the light can stay off. Those groups begin with that. A part has one group, which
 * begins with the part as it is. */
static int look_cells(int group) {
    if(look_part) return group?0:1+(int)accent_count(LOOKS,look_part-1);
    return LOOKS->count[group]+(group>=LOOK_WINDOWS && LOOKS->count[group]);
}
static int look_columns(void) { return look_part?ACCENT_COLUMNS:LOOK_COLUMNS; }
/* The compiler would divide by one or the other number of columns here, which the ARM60 cannot do. */
static int look_line(int cell) { return cell*(look_part?65536/ACCENT_COLUMNS+1:65536/LOOK_COLUMNS+1)>>16; }
static int look_lines(int group) { return look_line(look_cells(group)+look_columns()-1); }
static int look_rows(void) {
    int rows=1;
    for(int g=0;g<LOOK_GROUPS;g++) rows+=look_lines(g);
    return rows;
}
typedef struct { int group, cell, field, number, level; } LookSpot;
/* What lies there. Row zero is the first one of the colors. */
static LookSpot look_spot(int row,int column) {
    LookSpot s={0,0,LOOK_PAINT,0,0};
    int before=0;
    if(look_part) {
        s.number=s.cell=bound(row*ACCENT_COLUMNS+column,0,look_cells(0)-1);
        s.field=LOOK_ACCENT;
        if(s.cell) s.level=look_part-1==ACCENT_SPOILER?LOOKS->paint[s.cell-1].level:LOOKS->accent[look_part-2][s.cell-1].level;
        return s;
    }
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
static LookSpot look_cursor(void) { return look_spot(front_row?front_row-1:0,look_column); }
/* Put the cursor on what the car wears. */
static void look_place(void) {
    int at;
    front_row=1;
    if(look_part) at=(int)accent_get(accent_check(LOOKS,*accent_kept()),look_part-1);
    else {
        at=(int)look_get(look_check(LOOKS,*look_kept()),LOOK_PAINT)-1;
        for(int g=0;g<LOOK_WINDOWS && at>=LOOKS->count[g];g++) {
            at-=LOOKS->count[g];
            front_row+=look_lines(g);
        }
        if(at<0) at=0;
    }
    front_row+=look_line(at);
    look_column=at-look_line(at)*look_columns();
}
static void look_open(void) {
    front_page=PAGE_LOOKS;
    look_part=0;
    look_place();
}
/* The accents are free like the paints, and come with them. */
static int look_locked(const LookSpot *s) {
    return career_live() && !career_look_free(CAREER,SAVE,s->field==LOOK_ACCENT?LOOK_PAINT:s->field,s->level);
}
static unsigned look_price(const LookSpot *s) {
    return career_live() && s->field!=LOOK_ACCENT?career_look_cost(CAREER,&RECORDS->dress,s->field,(unsigned)s->number,s->level):0;
}
static unsigned look_number(const LookSpot *s) { /* What the car has kept of that kind. */
    return look_part?accent_get(accent_check(LOOKS,*accent_kept()),look_part-1):look_get(look_check(LOOKS,*look_kept()),s->field);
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
/* The place of a cell in its row. */
static int look_along(const LookSpot *s) { return s->cell-look_line(s->cell)*look_columns(); }
static void front_looks(int down) {
    int step=front_change(down);
    look_dress();
    accent_dress();
    if(!front_row) {
        /* Another part that this disc has colors for. */
        if(step) do look_part=front_wrap(look_part+step,1+ACCENTS); while(look_part && !accent_count(LOOKS,look_part-1));
        return;
    }
    if((down&2) && front_row==1) look_place(); /* Down into the colors. */
    LookSpot s=look_cursor();
    if(step) {
        /* On along the row, and at its end into the next one. */
        const LookSpot last=look_spot(front_row-1,look_columns()-1);
        look_column=look_along(&s)+step;
        if(look_column<0) {
            front_row=1+front_wrap(front_row-2,look_rows()-1);
            look_column=look_columns()-1;
        } else if(look_column>look_along(&last)) {
            front_row=1+front_wrap(front_row,look_rows()-1);
            look_column=0;
        }
        s=look_cursor();
    }
    if(look_part) {
        unsigned word=accent_set(accent_check(LOOKS,*accent_kept()),look_part-1,(unsigned)s.number);
        if((down&512) && accent_fits(look_part-1) && !look_locked(&s)) {
            *accent_kept()=word;
            unsaved=1;
        }
        accent_wear(word);
        return;
    }
    unsigned look=look_set(look_check(LOOKS,*look_kept()),s.field,(unsigned)s.number);
    if((down&512) && (!career_live() ||
                      career_look_buy(CAREER,SAVE,&RECORDS->dress,s.field,(unsigned)s.number,s.level)==CAREER_FINE)) {
        *look_kept()=look;
        unsaved=1;
    }
    look_wear(look);
}

/* ------------------------------------------------------------- drawing --- */

/* The colors of a group and their levels, with so many bytes from each to the next. */
typedef struct { const uint8_t *color, *level; int next; } LookInks;
static LookInks look_inks(int group) {
    const int part=look_part-1;
    if(look_part?part==ACCENT_SPOILER:group<LOOK_WINDOWS) {
        const LookPaint *p=LOOKS->paint;
        for(int g=0;!look_part && g<group;g++) p+=LOOKS->count[g];
        return (LookInks){p->facing,&p->level,sizeof(LookPaint)};
    }
    if(look_part) return (LookInks){LOOKS->accent[part-1]->color,&LOOKS->accent[part-1]->level,sizeof(LookInk)};
    if(group==LOOK_WINDOWS) return (LookInks){LOOKS->tint->glass,&LOOKS->tint->level,sizeof(LookTint)};
    return (LookInks){LOOKS->neon->light,&LOOKS->neon->level,sizeof(LookNeon)};
}
/* The cells of a group from its first row on, which begins at x and y. Each takes wide by high pixels, and the gaps two.
 * A page can have 192 of them, so this works out only once what is the same for all. */
static void look_draw_cells(int group,int row,int x,int y,int wide,int high) {
    const LookSpot here=look_cursor(), one=look_spot(row,0);
    const int columns=look_columns(), cells=look_cells(group), none=!one.number; /* The first cell can stand for no color. */
    const int worn=(int)look_number(&one)-one.number, cursor=front_row && here.group==group?here.cell:-1;
    LookInks ink=look_inks(group);
    int locked[4], at=x;
    for(int level=0;level<4;level++) {
        LookSpot s=one;
        s.level=level;
        locked[level]=look_locked(&s);
    }
    for(int cell=0,column=0;cell<cells;cell++,column++,at+=wide+2) {
        unsigned rgb=0x101c2c;
        if(column==columns) { column=0; at=x; y+=high+2; }
        if(cell || !none) {
            rgb=(unsigned)ink.color[0]<<16|(unsigned)ink.color[1]<<8|ink.color[2];
            if(locked[*ink.level&3]) rgb=rgb>>2&0x3f3f3f;
            ink.color+=ink.next;
            ink.level+=ink.next;
        }
        if(cell==cursor) h_line(at-2,y-2,wide+4,high+4,0xffffff);
        h_line(at,y,wide,high,rgb);
        if(!cell && none) h_line(at+wide/2-5,y+high/2-1,10,2,0x7f97ad);
        if(cell==worn) {
            h_line(at+wide/2-3,y+high/2-3,6,6,0x02091a);
            h_line(at+wide/2-2,y+high/2-2,4,4,0xffffff);
        }
    }
}
static const char *const look_group[LOOK_GROUPS]={"GLOSS","METALLIC","PEARL","WINDOWS","NEON"};
/* What Space does with the cell under the cursor. */
static void look_draw_answer(int x,int y,const LookSpot *s) {
    const unsigned price=look_price(s);
    const int locked=look_locked(s), on=(unsigned)s->number==look_number(s), poor=price>SAVE->cash && price;
    h_text(x,y,locked?"LOCKED":on?"ON YOUR CAR":poor?"TOO EXPENSIVE":price?"SPACE BUYS":"SPACE KEEPS IT",
           locked || (poor && !on)?H_HOT:on?H_WHITE:H_GOLD);
}
/* The colors of a part lie below the car, as on the page with the parts themselves. */
static void look_draw_accents(void) {
    static const char *const name[1+ACCENTS]={"WHOLE CAR","SPOILER","RIMS","EXHAUST","CALIPERS"};
    static const char *const plain[ACCENTS]={"AS THE CAR","NO PAINT","BARE METAL","IRON"};
    static const char *const lack[ACCENTS]={"FIT A SPOILER FIRST","FIT OTHER RIMS FIRST","FIT ANOTHER ONE FIRST","FIT BETTER BRAKES FIRST"};
    const int part=look_part-1;
    if(look_part) h_shade(20,352,600,74);
    front_top=look_part?362:94;
    front_line(0,"PAINT",name[look_part],0);
    if(!look_part) return;
    const LookSpot here=look_cursor();
    int finish=0, number=here.number;
    if(part==ACCENT_SPOILER) while(finish<LOOK_PEARL && number>LOOKS->count[finish]) number-=LOOKS->count[finish++];
    look_draw_cells(0,0,308,358,11,9);
    if(!accent_fits(part)) { h_text(46,403,lack[part],H_HOT); return; }
    if(!front_row) { h_text(46,403,"S PICKS A COLOR",H_COOL); return; }
    h_text(46,384,!here.number?plain[part]:part==ACCENT_SPOILER?look_group[finish]:"COLOR",H_WHITE);
    if(here.number) h_number(280,384,(unsigned)number,number>9?2:1,H_WHITE);
    look_draw_answer(46,403,&here);
}
static void front_draw_looks(void) {
    look_draw_accents();
    if(look_part) return;
    const LookSpot here=look_cursor();
    const int tight=look_rows()>16; /* The PC game has more colors than the made-up one. */
    int y=118, row=0;
    for(int g=0;g<LOOK_GROUPS;g++) {
        if(!look_cells(g)) continue;
        h_text(36,y,look_group[g],front_row && g==here.group?H_WHITE:H_COOL);
        y+=tight?15:17;
        look_draw_cells(g,row,36,y,24,tight?10:12);
        row+=look_lines(g);
        y+=look_lines(g)*(tight?12:14)+(tight?1:2);
    }
    if(!front_row) return;
    const unsigned price=look_price(&here);
    h_shade(392,32,224,career_live()?66:46);
    h_text(404,36,here.field==LOOK_PAINT?look_group[here.group]:here.field==LOOK_TINT?"WINDOW TINT":"NEON LIGHT",H_WHITE);
    if(here.number) h_number(606,36,(unsigned)here.cell+(here.field==LOOK_PAINT),here.cell>8?2:1,H_WHITE);
    else h_text(606-front_width("NONE"),36,"NONE",H_WHITE);
    look_draw_answer(404,56,&here);
    if(career_live()) {
        if(price && (unsigned)here.number!=look_number(&here)) career_money(606,56,price,H_GOLD);
        h_text(404,76,"CASH",H_COOL);
        career_money(606,76,SAVE->cash,H_WHITE);
    }
}
