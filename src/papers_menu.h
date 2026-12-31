/* SPDX-License-Identifier: Apache-2.0
 * The pages of the papers in the menu: the rankings and the magazines of the
 * career with their covers, the player's name, and the credits. The rules are
 * in papers.h. Part of front.h. */
#pragma once

enum { ISSUE_ROWS=10, ISSUE_LINE=22 };  /* What the list of magazines shows at once, and how far its lines are apart. */
enum { ROLL_TOP=84, ROLL_BOTTOM=424, ROLL_FAST=8, ROLL_FADE=48 }; /* Rows of the screen, and pixels for each picture. */
static int paper_page;                  /* Of the rankings. */
static int issue_row;                   /* The magazine under the cursor in the last picture, counted from one. */
static int name_from;                   /* The page that opened the one with the name. */
static struct { const uint8_t *line; int y, here; } roll; /* The first line that is not above the page yet, and where it is. here
                                         * says that the credits are in memory. */

_Static_assert(HUB_PAPERS+sizeof(PaperTable)<=HUB_CREDITS && HUB_CREDITS+2048*PAPER_ROLL<=HUB_STACK-0x8000,"the papers reach the stack");
_Static_assert(PAPER_COURSES==HUB_COURSES,"courses without a record");

/* ------------------------------------------------------------- the rules --- */

/* The highest level among the vinyls of the player's car. The list of its vinyls is in memory once the car is complete. */
static int paper_vinyl(void) {
    int found=0;
    if(livery_here() && livery_listed()) for(int layer=0;layer<SKIN_LAYERS;layer++) {
        int at=livery_find(livery_number(EXTRAS->own[layer]));
        if(at>=0 && VINYLS->vinyl[at].level>found) found=VINYLS->vinyl[at].level;
    }
    return found;
}
/* The magazines that events, parts and looks have brought since the last visit to the map of the career. */
static void papers_collect(void) {
    uint8_t level[STYLE_LOOKS];
    uint32_t all;
    papers_due=0;
    if(!papers_here() || !SAVE->car) return;
    career_looks(level);
    all=paper_earned(PAPERS,SAVE,career_worn(),career_stars()->stars,paper_looks(level,paper_vinyl(),paper_decal(EXTRAS->own_sticker)));
    all&=~EXTRAS->issues;
    if(!all) return;
    EXTRAS->issues|=all;
    EXTRAS->fresh|=all;
    unsaved=1;
}
/* A race is over. On the hardest level it may have beaten the record of its track, and the first one of each kind brings a magazine. */
static void papers_race(void) {
    unsigned value=(unsigned)driver.best_lap;
    uint32_t won;
#ifdef NSFU_DRIFT_COURSE
    value=(unsigned)slide.score;
#endif
    paper_beaten=0;
    if(!papers_here() || !(career_live()?SAVE->level==2:HUB->pro==QUICK_PRO && lineup.rivals)) return;
    won=paper_record(PAPERS,HUB->course,(unsigned)mode,value,(unsigned)JOB->laps);
    paper_beaten=won!=0;
    if(!SAVE->car) return;
    won&=~EXTRAS->issues;
    EXTRAS->issues|=won;
    EXTRAS->fresh|=won;
}

/* -------------------------------------------------------------- moving ---- */

static void name_open(int from) {
    name_from=from;
    front_page=PAGE_NAME;
    front_row=0;
}
static void name_close(void) {
    name_trim(EXTRAS->name);
    unsaved=1;
    front_page=name_from;
    front_row=name_from==PAGE_OPTIONS?SET_NAME:0;
}
/* The page has a keyboard. W, S, A and D move over it. Returns zero to leave. */
static int front_name(int down) {
    int column=front_row%NAME_COLUMNS, line=front_row/NAME_COLUMNS;
    if((down&64) || ((down&512) && front_row==NAME_DONE)) return 0;
    if(down&3) line=front_wrap(line+((down&2)?1:-1),NAME_KEYS/NAME_COLUMNS);
    column=front_wrap(column+front_change(down),NAME_COLUMNS);
    front_row=line*NAME_COLUMNS+column;
    if(down&512) name_press(EXTRAS->name,front_row);
    return 1;
}
static void credits_open(void) {
    roll.line=ROLL;
    roll.y=ROLL_BOTTOM;
}
static void credits_close(void) {
    front_page=PAGE_OPTIONS;
    front_row=SET_CREDITS;
}
static int credits_wait(void) { return front_page==PAGE_CREDITS && !roll.here; }
/* The drive has read them. Without them the page is empty. */
static void credits_here(int good) {
    if(!good) *(volatile uint8_t *)HUB_CREDITS=0;
    roll.here=1;
}
/* The lines go up on their own, faster while S is held, and back while W is. Behind the last one they begin again. */
static void credits_move(void) {
    int held=JOB->keys;
    if(!roll.here) return;
    roll.y-=held&2?ROLL_FAST:held&1?-ROLL_FAST:1;
    while(roll.y>ROLL_TOP && roll.line!=ROLL) {
        roll.line=roll_back(roll.line,ROLL);
        roll.y-=roll_high[*roll.line];
    }
    if(roll.line==ROLL && roll.y>ROLL_BOTTOM) roll.y=ROLL_BOTTOM;
    while(*roll.line && roll.y+roll_high[*roll.line]<=ROLL_TOP) {
        roll.y+=roll_high[*roll.line];
        roll.line=roll_next(roll.line);
    }
    if(!*roll.line) { roll.line=ROLL; roll.y=ROLL_BOTTOM; }
}
static void ranks_open(void) {
    front_page=PAGE_RANKS;
    front_row=0;
}
/* The list opens at the first new magazine. */
static void issues_open(void) {
    front_page=PAGE_ISSUES;
    front_row=0;
    for(int i=ISSUES;i--;) if(EXTRAS->fresh>>i&1) front_row=i;
    issue_row=1+front_row;
}
/* Its cover shows the car as it is now. The mask lies in the places of some rivals, who come back for the next race. */
static int cover_here(int n) { return JOB->riders && HUB_DISC->room[0].sectors && EXTRAS->issues>>n&1 && PAPERS->cover[n].lba; }
static unsigned cover_behind(void) { return PAPERS->cover[front_row].lba+COVER_SECTORS; }
static int cover_lacks(void) { return front_page==PAGE_COVER && cover_mask!=cover_behind() && cover_lost!=cover_behind(); }
static void cover_fetch(void) {
    const HubLoad mask={cover_behind(),MASK_SECTORS,HUB_DISC->room[0].target,field_place(0)};
    for(int i=0;i<FIELD_CARS-1 && field_place(i)<field_place(0)+2048*MASK_SECTORS;i++) HUB->ride[i]=0;
    cover_mask=0;
    front_coming.lba=mask.lba;
    front_reading=READ_MASK;
    hub_start(&mask,mask.target,mask.offset);
}
/* The next magazine in this direction whose cover the player has. Without another one the page stays as it is. */
static int cover_next(int n,int step) {
    do n=front_wrap(n+step,ISSUES); while(n!=front_row && !cover_here(n));
    return n;
}
static void cover_update(int down) {
    int step=front_change(down);
    if(down&64) front_page=PAGE_ISSUES;
    else if(step) front_row=cover_next(front_row,step);
}
/* A magazine is no longer new when the player goes on from it. */
static void issues_seen(void) {
    int now=front_page==PAGE_ISSUES || front_page==PAGE_COVER?1+front_row:0;
    if(issue_row && issue_row!=now && EXTRAS->fresh>>(issue_row-1)&1) {
        EXTRAS->fresh&=~(1u<<(issue_row-1));
        unsaved=1;
    }
    issue_row=now;
}
/* The keys on the two pages of the career. */
static void papers_update(int down) {
    int step=front_change(down);
    if(front_page==PAGE_ISSUES) {
        if((down&512) && cover_here(front_row)) front_page=PAGE_COVER;
    } else if(step) paper_page=front_wrap(paper_page+step,PAPER_PAGES);
    else if(down&512) name_open(PAGE_RANKS);
}

/* ------------------------------------------------------------- drawing ---- */

/* What a page of the rankings is about. */
static const char *paper_kind(int page) {
    unsigned mode=PAPERS->mode[page];
    return mode==CIRCUIT?"CIRCUIT":mode==DRAG?"DRAG":mode==SPRINT?"SPRINT":"DRIFT";
}
static void front_draw_ranks(void) {
    const uint8_t *list=PAPERS->list[paper_last(CAREER,SAVE)][paper_page];
    const char *kind=paper_kind(paper_page);
    int mine=paper_place(PAPERS,SAVE,paper_page), y=140;
    h_text(54,112,kind,H_GOLD);
    front_arrow(47,114,-1,0xffcb45);
    front_arrow(60+front_width(kind),114,1,0xffcb45);
    h_line(40,131,252,1,0x43617c);
    for(int i=1;i<=PAPER_PLACES;i++,y+=21) {
        int me=i==mine;
        if(me) {
            h_slash(36,y-3,262,20,0x123f58);
            h_slash(30,y-3,5,20,0x55eafa);
        }
        h_number(70,y,(unsigned)i,i>9?2:1,me?H_WHITE:H_COOL);
        h_text(86,y,me?player_name:PAPERS->racer[list[i-1]&(PAPER_RACERS-1)],me?H_GOLD:i==1?H_WHITE:H_COOL);
    }
    if(mine) return;
    h_line(40,y+1,252,1,0x43617c);
    h_text(56,y+8,"-",H_COOL);
    h_text(86,y+8,player_name,H_WHITE);
    h_text(290-front_width("NO PLACE YET"),y+8,"NO PLACE YET",H_COOL);
}
static void front_draw_issues(void) {
    static const char *const how[]={"WIN MORE EVENTS","FIT NINE PARTS OF LEVEL 1 OR BETTER","FIT NINE PARTS OF LEVEL 2 OR BETTER","FIT NINE PARTS OF LEVEL 3",
        "GET A STAR FOR THE LOOKS OF YOUR CAR","GIVE YOUR CAR A NEW LOOK FROM BUMPER TO BUMPER","WEAR LEVEL 2 FROM BUMPER TO BUMPER, PAINT AND STICKERS TOO",
        "WEAR LEVEL 3 EVERYWHERE, ALSO ON THE LIGHTS","UNIQUE HOOD, SPOILER, RIMS AND VINYLS, AND LEVEL 3 ELSEWHERE",
        "BEAT THE RECORD OF A DRAG STRIP ON HARD OR PRO","BEAT THE RECORD OF A CIRCUIT ON HARD OR PRO","BEAT THE RECORD OF A DRIFT TRACK ON HARD OR PRO",
        "BEAT THE RECORD OF A SPRINT ON HARD OR PRO"};
    int first=bound(front_row-ISSUE_ROWS/2,0,ISSUES-ISSUE_ROWS), y=96, have=EXTRAS->issues>>front_row&1;
    h_shade(24,88,592,ISSUE_LINE*ISSUE_ROWS+82);
    for(int i=0;i<ISSUE_ROWS;i++,y+=ISSUE_LINE) {
        int n=first+i, on=n==front_row, mine=EXTRAS->issues>>n&1;
        if(on) {
            h_slash(30,y-3,572,21,0x123f58);
            h_slash(24,y-3,5,21,0x55eafa);
        }
        h_number(70,y,(unsigned)n+1,n>8?2:1,H_COOL);
        h_text(86,y,mine?PAPERS->about[n].title:"NOT YET",mine?on?H_WHITE:H_COOL:0x2a3c44);
        if(EXTRAS->fresh>>n&1) h_text(598-front_width("NEW"),y,"NEW",H_GOLD);
    }
    h_line(40,y,560,1,0x43617c);
    if(have) career_text(46,y+8,PAPERS->about[front_row].text,0);
    else h_text(46,y+8,how[front_row<ISSUE_PARTS?0:1+front_row-ISSUE_PARTS],H_COOL);
}
/* The picture has it all. Its lower left corner is free for the keys, see CORNER in scripts/covers.py. */
static void front_draw_cover(void) {
    front_turns=cover_next(front_row,1)!=front_row;
    if(front_turns) {
        h_text(16,420,"A/D",H_GOLD);
        h_text(56,420,"MORE",H_COOL);
    }
    h_text(16,444,"E",H_GOLD);
    h_text(56,444,"BACK",H_COOL);
}
static void front_draw_name(void) {
    volatile char *name=EXTRAS->name;
    int length=name_length(name);
    char shown[NAME_BYTES];
    for(int i=0;i<NAME_BYTES;i++) shown[i]=name[i];
    front_title(46,118,shown,H_WHITE);
    if(length<NAME_LONGEST) h_line(46+front_broad(shown),146,18,3,JOB->frame>>4&1?0x55eafa:0x17527a);
    h_line(46,156,248,1,0x43617c);
    for(int i=0;i<NAME_KEYS;i++) {
        int x=42+26*(i%NAME_COLUMNS), y=172+32*(i/NAME_COLUMNS), c=name_key[i], on=i==front_row;
        if(on) h_line(x-4,y-5,25,26,0x1c6284);
        if(c==' ') h_line(x+1,y+12,11,2,on?0xffffff:0x9ccfe8);
        else if(i==NAME_ERASE) front_arrow(x+10,y+2,-1,on?0xffffff:0xffcb45);
        else if(i==NAME_DONE) h_text(x-2,y,"OK",on?H_WHITE:H_GOLD);
        else h_char(x,y,c,on?H_WHITE:H_COOL);
    }
    h_text(46,308,length?"FOR RESULTS AND RANKINGS":"WITHOUT ONE YOU ARE YOU",H_COOL);
}
/* Letters that are near the upper or the lower end are dark. */
static unsigned roll_ink(unsigned ink,int y) {
    unsigned part=(unsigned)bound(y-ROLL_TOP<ROLL_BOTTOM-y?y-ROLL_TOP:ROLL_BOTTOM-y,0,ROLL_FADE)*5; /* Up to 240 of 256. */
    return ((ink&0xff00ff)*part>>8&0xff00ff)|((ink>>8&255)*part&0xff00);
}
static void front_draw_credits(void) {
    const uint8_t *line=roll.line;
    int y=roll.y;
    if(!roll.here) return;
    h_shade(70,ROLL_TOP-4,500,ROLL_BOTTOM-ROLL_TOP+8);
    for(;*line && y<ROLL_BOTTOM;y+=roll_high[*line],line=roll_next(line)) {
        const char *text=(const char *)line+1;
        int high=*line==ROLL_TITLE?30:16;
        if(y<ROLL_TOP || y+high>ROLL_BOTTOM) continue;
        if(*line==ROLL_TITLE) front_title(320-front_broad(text)/2,y,text,roll_ink(H_WHITE,y+15));
        else h_text(320-front_width(text)/2,y,text,roll_ink(*line==ROLL_HEAD?H_GOLD:H_COOL,y+8));
    }
}
