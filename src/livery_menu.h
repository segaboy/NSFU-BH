/* SPDX-License-Identifier: Apache-2.0
 * The page with the vinyls of the car: which of its four layers, a kind, one
 * vinyl of that kind and up to three colors for it. What the player picks
 * stays on the car at once. In the career some are locked, and those the
 * page only shows. Part of front.h. */
#pragma once

enum { VINYL_LAYER, VINYL_KIND, VINYL_PICK, VINYL_INK };
enum { VINYL_UNIQUE=15, VINYL_MAKERS };  /* Among the groups of scripts/skins.py. */
enum { VINYL_PRIZE=254 };                /* In place of the points: an event of the career has it. */
enum { VINYL_FRONT=36500 };              /* The plate shows the hood from the front and a little from the side. */
enum { INK_COLUMNS=16, INK_WIDE=16, INK_HIGH=12, INK_BOARD=0x24384f };
static int vinyl_layer;                  /* The one on display. Zero is on top. */
static uint32_t vinyl_new;               /* What the player tries there. */
static int vinyl_inks;                   /* The cursor is among the colors. */
static const char *const vinyl_group[HUB_VINYL_GROUPS]={"TEAR","TEAR HOOD","STRIPES","STRIPES HOOD","SPLASH","MODERN",
    "MODERN HOOD","FLAMES","FLAMES HOOD","LIGHTNING","LIGHTNING HOOD","FLAGS","TRIBAL","TRIBAL HOOD","WILD","UNIQUE",
    "MAKERS","BODY"};

static volatile unsigned *livery_kept(void) { return career_live()?EXTRAS->own:EXTRAS->layer[HUB->car]; }
static volatile unsigned *decal_kept(void);
/* Show the car in its own vinyls and stickers, with the ones that the player tries. In the career only one car has any. */
static void livery_dress(void) {
    int none=career_live() && HUB->car+1!=career_ride(CAREER,SAVE);
    for(int i=0;i<SKIN_LAYERS;i++) livery_view[i]=none?0:livery_kept()[i];
    for(int i=0;i<STICKER_WORDS;i++) sticker_view[i]=none?0:decal_kept()[i];
    if(front_page==PAGE_VINYLS) livery_view[vinyl_layer]=vinyl_new;
    if(front_page==PAGE_PRIZE) prize_paint();
    if(front_page==PAGE_DECALS) decal_dress();
}
static void livery_open(void) {
    front_page=PAGE_VINYLS;
    front_row=VINYL_KIND;
    vinyl_layer=vinyl_inks=0;
    vinyl_new=livery_kept()[0];
}

/* A layer holds a color for each of three inks, also for a vinyl that takes fewer. */
static uint32_t vinyl_dye(uint32_t layer,int i,unsigned ink) {
    return (layer&~(127u<<(10+7*i)))|ink<<(10+7*i);
}
/* The points that it waits for, or none if they never bring it. */
static unsigned vinyl_needs(int at) {
    unsigned prize=VINYLS->vinyl[at].unlock;
    return style_here() && prize && prize<=STYLE->prizes?STYLE->prize[prize-1].points:0;
}
static int vinyl_free(int at) {
    unsigned points;
    if(!career_live() || !VINYLS->vinyl[at].unlock) return 1;
    if(VINYLS->vinyl[at].unlock==VINYL_PRIZE) return (int)(EXTRAS->prizes.gained>>PRIZE_VINYLS);
    points=vinyl_needs(at);
    return points && EXTRAS->style>=points;
}
static int ink_free(unsigned ink) {
    return !career_live() || ink>=LOOKS->inks || career_look_free(CAREER,SAVE,LOOK_PAINT,LOOKS->ink[ink].level);
}
/* Whether the player may have a layer like this. */
static int vinyl_allowed(uint32_t layer) {
    int at=livery_find(livery_number(layer));
    if(at<0) return 1;
    for(int i=0;i<VINYLS->vinyl[at].inks;i++) if(!ink_free(livery_ink(layer,i))) return 0;
    return vinyl_free(at);
}
/* A vinyl can only be in one layer. Single pieces and the names of makers show up once they are unlocked. */
static int vinyl_offered(int at) {
    int group=VINYLS->vinyl[at].group;
    for(int i=0;i<SKIN_LAYERS;i++)
        if(i!=vinyl_layer && livery_number(livery_kept()[i])==VINYLS->vinyl[at].number) return 0;
    return (group!=VINYL_UNIQUE && group!=VINYL_MAKERS) || vinyl_free(at);
}
/* The side of the car that the plate shows for it: the hood, or any with -1. */
static int vinyl_side(void) {
    static const uint32_t hoods=1u<<1|1u<<3|1u<<6|1u<<8|1u<<10|1u<<13;
    int at=livery_listed()?livery_find(livery_number(vinyl_new)):-1;
    return at>=0 && hoods>>VINYLS->vinyl[at].group&1?VINYL_FRONT:-1;
}
static int vinyl_alike(int at,int group) { return at>=0 && at<VINYLS->count && VINYLS->vinyl[at].group==group; }
/* The next one of its kind to either side. */
static int vinyl_beside(int at,int step) {
    int group=VINYLS->vinyl[at].group, next=at;
    do {
        if(vinyl_alike(next+step,group)) next+=step;
        else while(vinyl_alike(next-step,group)) next-=step;
    } while(next!=at && !vinyl_offered(next));
    return next;
}
/* The first one of the next kind. Before the first kind and behind the last one comes none, which is -1. */
static int vinyl_other(int at,int step) {
    int count=VINYLS->count, group=at<0?-1:VINYLS->vinyl[at].group, next=at<0 && step<0?count:at;
    do next+=step; while(next>=0 && next<count && (vinyl_alike(next,group) || !vinyl_offered(next)));
    if(next<0 || next>=count) return -1;
    for(int i=next;vinyl_alike(i,VINYLS->vinyl[next].group);i--) if(vinyl_offered(i)) next=i;
    return next;
}
/* Try a layer on the car. It stays unless something in it is locked. */
static void vinyl_try(uint32_t layer) {
    vinyl_new=layer;
    HUB->error=0;
    if(vinyl_allowed(layer)) livery_kept()[vinyl_layer]=layer;
}
static void vinyl_pick(int at) {
    /* The colors stay. A layer that never had any gets the second, the first and the third. */
    uint32_t inks=vinyl_new?vinyl_new&~1023u:1u<<10|0u<<17|2u<<24;
    vinyl_try(inks|(at<0?0:VINYLS->vinyl[at].number));
}
static int vinyl_rows(void) {
    int at=livery_find(livery_number(vinyl_new));
    return at<0?VINYL_PICK:VINYL_INK+VINYLS->vinyl[at].inks;
}
/* Among the colors, all four directions count. */
static void vinyl_mix(int down) {
    int i=front_row-VINYL_INK, step=front_change(down), old=(int)livery_ink(vinyl_new,i), ink=old+step;
    if(!step) {
        ink+=down&2?INK_COLUMNS:down&1?-INK_COLUMNS:0;
        if(ink<0 || ink>=LOOKS->inks) ink=old;
    }
    if(ink!=old) vinyl_try(vinyl_dye(vinyl_new,i,(unsigned)front_wrap(ink,LOOKS->inks)));
    if(down&(64|512)) vinyl_inks=0;
}
/* Zero when the player leaves the page. */
static int front_liveries(int down) {
    int step=front_change(down), at=livery_find(livery_number(vinyl_new)), space=down&512;
    if(!livery_listed()) return !(down&64);
    if(vinyl_inks) { vinyl_mix(down); return 1; }
    if(down&64) return 0;
    if(down&3) {
        front_row=front_wrap(front_row+((down&2)?1:-1),vinyl_rows());
        vinyl_new=livery_kept()[vinyl_layer]; /* Without what was only on show. */
        return 1;
    }
    if(front_row==VINYL_LAYER) {
        int next=front_wrap(vinyl_layer+(space?1:step),SKIN_LAYERS);
        volatile unsigned *kept=livery_kept();
        if(space) {
            /* Exchange it with the layer below. */
            unsigned other=kept[next];
            kept[next]=kept[vinyl_layer];
            kept[vinyl_layer]=other;
        }
        if(next!=vinyl_layer) {
            vinyl_layer=next;
            vinyl_new=kept[next];
        }
    } else if(front_row==VINYL_KIND) {
        if(step || space) vinyl_pick(vinyl_other(at,step?step:1));
    } else if(front_row==VINYL_PICK) {
        if(step || space) vinyl_pick(vinyl_beside(at,step?step:1));
    } else if(space) vinyl_inks=1;
    else if(step) vinyl_mix(down);
    return 1;
}

/* ------------------------------------------------------------- drawing --- */

static unsigned ink_color(unsigned ink) {
    const uint8_t *c=LOOKS->ink[ink].color;
    unsigned rgb=(unsigned)c[0]<<16|(unsigned)c[1]<<8|c[2];
    return ink_free(ink)?rgb:rgb>>2&0x3f3f3f;
}
/* All of the colors, below the rows, with a frame around the one in the layer. The board behind
 * them shows where a black one is. */
static void vinyl_draw_inks(int y,unsigned worn) {
    const LookInk *ink=LOOKS->ink;
    int x=36, full=(int)LOOKS->inks/INK_COLUMNS, rest=(int)LOOKS->inks%INK_COLUMNS, locked[4];
    for(int level=0;level<4;level++) locked[level]=career_live() && !career_look_free(CAREER,SAVE,LOOK_PAINT,level);
    h_line(x-2,y-2,INK_COLUMNS*INK_WIDE+2,full*INK_HIGH+2,INK_BOARD);
    if(rest) h_line(x-2,y+full*INK_HIGH,rest*INK_WIDE+2,INK_HIGH,INK_BOARD);
    for(unsigned i=0;i<LOOKS->inks;i++,ink++) {
        const unsigned rgb=(unsigned)ink->color[0]<<16|(unsigned)ink->color[1]<<8|ink->color[2];
        if(i==worn) h_line(x-2,y-2,INK_WIDE+2,INK_HIGH+2,0xffffff);
        h_line(x,y,INK_WIDE-2,INK_HIGH-2,locked[ink->level&3]?rgb>>2&0x3f3f3f:rgb);
        if(i%INK_COLUMNS==INK_COLUMNS-1) { x=36; y+=INK_HIGH; }
        else x+=INK_WIDE;
    }
}
/* Two numbers, like 7/31. */
static const char *vinyl_count(unsigned number,unsigned count) {
    static char text[8];
    char *p=text+sizeof(text)-1;
    do *--p=(char)('0'+count%10); while(count/=10);
    *--p='/';
    do *--p=(char)('0'+number%10); while(number/=10);
    return p;
}
static void front_draw_liveries(void) {
    static const char *const digit[]={"1","2","3","4"}, *const color[]={"COLOR 1","COLOR 2","COLOR 3"};
    int at=livery_find(livery_number(vinyl_new)), inks;
    if(!livery_listed()) return;
    inks=at<0?0:VINYLS->vinyl[at].inks;
    front_line(VINYL_LAYER,"LAYER",digit[vinyl_layer],0);
    for(int i=0;i<SKIN_LAYERS;i++) {
        int used=livery_find(livery_number(livery_view[i]))>=0, y=front_top+2;
        h_line(120+14*i,y,10,10,i==vinyl_layer?0xffcb45:0x43617c);
        if(!used) h_line(122+14*i,y+2,6,6,0x071526);
    }
    front_line(VINYL_KIND,"KIND",at<0?"NONE":vinyl_group[VINYLS->vinyl[at].group],0);
    if(at>=0) {
        /* Which one it is among all of its kind. */
        int first=at, last=at, group=VINYLS->vinyl[at].group;
        while(vinyl_alike(first-1,group)) --first;
        while(vinyl_alike(last+1,group)) ++last;
        front_line(VINYL_PICK,"VINYL",vinyl_count((unsigned)(at-first+1),(unsigned)(last-first+1)),0);
    }
    for(int i=0;i<inks;i++) {
        int row=VINYL_INK+i, y=front_top+front_pitch*row;
        front_line(row,color[i],0,0);
        h_line(230,y-2,52,18,INK_BOARD);
        h_line(232,y,48,14,ink_color(livery_ink(vinyl_new,i)));
        if(row!=front_row) continue;
        front_arrow(222,y+2,-1,0xffcb45);
        front_arrow(286,y+2,1,0xffcb45);
    }
    if(front_row>=VINYL_INK) {
        vinyl_draw_inks(front_top+front_pitch*(VINYL_INK+SKIN_INKS)+4,livery_ink(vinyl_new,front_row-VINYL_INK));
        h_text(46,384,vinyl_inks?"WASD PICK   SPACE DONE":"SPACE OPENS THE COLORS",vinyl_inks?H_WHITE:H_COOL);
    } else if(front_row==VINYL_LAYER) h_text(46,384,"SPACE MOVES IT ONE DOWN",H_COOL);
    int free=vinyl_allowed(vinyl_new), points=career_live() && style_here();
    unsigned needs=at<0 || vinyl_free(at)?0:vinyl_needs(at);
    h_shade(392,32,224,points?66:46);
    h_text(404,36,at<0?"NO VINYL IN THIS LAYER":VINYLS->vinyl[at].name,H_WHITE);
    h_text(404,56,at<0?"LAYER 1 LIES ON TOP":free?"ON YOUR CAR":needs?"LOCKED UNTIL":vinyl_free(at)?"LOCKED COLOR":"LOCKED",
           free?H_COOL:H_HOT);
    if(needs) front_sum(606,56,needs,H_HOT);
    if(!points) return;
    h_text(404,76,"STYLE POINTS",H_COOL);
    front_sum(606,76,EXTRAS->style,H_WHITE);
}
