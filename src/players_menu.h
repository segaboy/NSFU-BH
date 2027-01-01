/* SPDX-License-Identifier: Apache-2.0
 * The page with the players, and the one with the keyboard for a name. The
 * rules are in players.h and name.h. Part of front.h. */
#pragma once
#define PLAYERS ((PlayerPage *)HUB_PLAYERS)
_Static_assert(HUB_PLAYERS+4*PLAYER_NOW*PLAYER_WORDS==0x1a0000u && HUB_PLAYERS+4*(PLAYER_NOW+1)*PLAYER_WORDS<=HUB_SKIN,"the pages of the players");

static int players_from;                /* The page that opened the one with the players. */
static int player_does;                 /* What Space does to the player under the cursor. Zero lets them play. One changes the name of
                                         * the one who plays, and deletes everybody else, */
static int player_sure;                 /* but only when it is pressed again. */
static int player_next;                 /* The place of the one who comes next, */
static int player_new;                  /* and whether nobody has played there before. */
static char name_typed[NAME_BYTES];     /* What stands above the keyboard, */
static int name_from, name_new;         /* the page that opened it, whether it is about a new player, */
static int name_twice;                  /* and whether somebody else has this name. */

/* -------------------------------------------------------------- moving ---- */

static void name_ask(int from,int fresh) {
    for(int i=0;i<NAME_BYTES;i++) name_typed[i]=fresh?0:EXTRAS->name[i];
    name_from=from;
    name_new=fresh;
    name_twice=0;
    front_page=PAGE_NAME;
    front_row=0;
}
static void name_open(int from) { name_ask(from,0); }
/* Who has a name yet is here to play. The others are here for a name. */
static void player_offer(int row) {
    uint8_t list[PLAYERS_MOST];
    front_row=row;
    player_sure=0;
    player_does=row<player_list(PLAYERS,list) && list[row]==player_now(PLAYERS) && !*EXTRAS->name;
}
/* The cursor starts at the one who plays. */
static void players_open(int from) {
    uint8_t list[PLAYERS_MOST];
    int row=player_list(PLAYERS,list);
    while(row && list[--row]!=player_now(PLAYERS)) {}
    players_from=from;
    front_page=PAGE_PLAYERS;
    player_offer(row);
}
static void players_close(void) {
    front_page=players_from;
    front_row=players_from==PAGE_OPTIONS?SET_NAME:0;
}
/* The game begins with the question who is here, if more than one player could be. */
static void players_ask(void) {
    uint8_t list[PLAYERS_MOST];
    if(!HUB->boots && player_list(PLAYERS,list)>1) players_open(PAGE_MAIN);
}
/* The menu waits for the drive first. front_fetch() has nothing to read then, and calls player_go(). */
static void player_call(int player,int fresh) {
    player_next=player;
    player_new=fresh;
    front_launch=LAUNCH_PLAYER;
}
/* The other page comes to the place of this one, and the race program starts once more, as if the power had just come on. */
static void player_go(void) {
    front_keep();
    player_change(PLAYERS,player_next);
    if(player_new) for(int i=0;i<NAME_BYTES;i++) EXTRAS->name[i]=name_typed[i];
    for(unsigned i=0;i<sizeof(CareerRun)/4;i++) ((volatile unsigned *)RUN)[i]=0;
    HUB->other=1;
    front_pick=HUB->course;
    front_launch=LAUNCH_LOADING;
    mute();
}
/* Two players never have the same name. Whoever leaves with it all the same goes without a new one. */
static void name_close(void) {
    int given;
    name_trim(name_typed);
    given=*name_typed!=0;
    if(!name_twice) {
        name_twice=given && player_taken(PLAYERS,name_typed,name_new?PLAYERS_MOST:player_now(PLAYERS));
        if(name_twice) return;
        if(!name_new) for(int i=0;i<NAME_BYTES;i++) EXTRAS->name[i]=name_typed[i];
        else if(given) { player_call(player_free(PLAYERS),1); return; }
        unsaved=1;
    }
    if(name_from==PAGE_PLAYERS) {
        uint8_t list[PLAYERS_MOST];
        players_open(players_from);
        if(name_new) player_offer(player_list(PLAYERS,list));
        return;
    }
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
    if((down&512) && name_press(name_typed,front_row)) name_twice=0;
    return 1;
}
/* Returns zero to leave. */
static int front_players(int down) {
    uint8_t list[PLAYERS_MOST];
    int count=player_list(PLAYERS,list), row=front_row, player=row<count?list[row]:player_free(PLAYERS), me=row<count && player==player_now(PLAYERS);
    if((down&64) || ((down&512) && me && !player_does)) return 0;
    if(down&3) player_offer(front_wrap(row+((down&2)?1:-1),count+1));
    else if(row==count) {
        if((down&512) && player<PLAYERS_MOST) name_ask(PAGE_PLAYERS,1);
    } else if(front_change(down)) {
        player_does^=1;
        player_sure=0;
    } else if(!(down&512)) return 1;
    else if(me) name_open(PAGE_PLAYERS);
    else if(!player_does) player_call(player,0);
    else if(!player_sure) player_sure=1;
    else {
        player_drop(PLAYERS,player);
        player_offer(row);
        unsaved=1;
    }
    return 1;
}

/* ------------------------------------------------------------- drawing --- */

/* Whoever has no name is a number among the others. */
static const char *player_called(int player) {
    static char plain[]="PLAYER 1";
    const char *name=(const char *)player_extras(PLAYERS,player_page(PLAYERS,player))->name;
    plain[7]=(char)('1'+player);
    return *name?name:plain;
}
/* Whose game comes next. */
static const char *player_coming(void) { return player_new?name_typed:player_called(player_next); }
static void front_draw_players(void) {
    uint8_t list[PLAYERS_MOST];
    int count=player_list(PLAYERS,list), full=player_free(PLAYERS)==PLAYERS_MOST;
    const char *hint=full?"THERE IS ROOM FOR EIGHT":"STARTS WITH A NEW CAREER";
    for(int i=0;i<count;i++) {
        int y=front_top+front_pitch*i, page=player_page(PLAYERS,list[i]), me=page==PLAYER_NOW, on=i==front_row;
        front_line(i,player_called(list[i]),!on?0:!player_does?"PLAY":me?"NAME":"DELETE",0);
        if(me) h_text(46,y,player_called(list[i]),H_GOLD);
        if(on) hint=me?player_does?"FOR RESULTS AND RANKINGS":"PLAYS NOW":!player_does?"THEIR GAME GOES ON":
                    player_sure?"PRESS SPACE AGAIN":"CAREER, CARS AND RECORDS GO";
        else if(career_here()) {
            unsigned wins=player_records(PLAYERS,page)->career.wins;
            h_text(280-front_width("WON"),y,"WON",H_COOL);
            h_number(270-front_width("WON"),y,wins,wins>99?3:wins>9?2:1,H_WHITE);
        }
    }
    front_line(count,"NEW PLAYER",full?"NO ROOM":0,1);
    h_text(46,344,hint,front_row<count && player_sure?H_HOT:H_COOL);
}
static void front_draw_name(void) {
    int length=name_length(name_typed);
    front_title(46,118,name_typed,H_WHITE);
    if(length<NAME_LONGEST) h_line(46+front_broad(name_typed),146,18,3,JOB->frame>>4&1?0x55eafa:0x17527a);
    h_line(46,156,248,1,0x43617c);
    for(int i=0;i<NAME_KEYS;i++) {
        int x=42+26*(i%NAME_COLUMNS), y=172+32*(i/NAME_COLUMNS), c=name_key[i], on=i==front_row;
        if(on) h_line(x-4,y-5,25,26,0x1c6284);
        if(c==' ') h_line(x+1,y+12,11,2,on?0xffffff:0x9ccfe8);
        else if(i==NAME_ERASE) front_arrow(x+10,y+2,-1,on?0xffffff:0xffcb45);
        else if(i==NAME_DONE) h_text(x-2,y,"OK",on?H_WHITE:H_GOLD);
        else h_char(x,y,c,on?H_WHITE:H_COOL);
    }
    h_text(46,308,name_twice?"SOMEBODY HAS THIS NAME":length?"FOR RESULTS AND RANKINGS":name_new?"WHO ARE YOU?":"WITHOUT ONE YOU ARE YOU",name_twice?H_HOT:H_COOL);
}
