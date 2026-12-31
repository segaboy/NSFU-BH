/* SPDX-License-Identifier: Apache-2.0
 * Several players, each with a career, cars, records and options. All
 * programs know only the save page of profile.h, which is that of the one who
 * plays. The pages of the others rest in front of it, and the drive writes
 * all of them to one file. Nothing in here touches the board, so
 * tests/players.c runs it on a PC too. */
#pragma once
enum { PLAYER_NOW=PLAYERS_MOST, PLAYER_WORDS=1024 }; /* The page behind the last place is that of the one who plays. */
typedef volatile unsigned PlayerPage[PLAYER_WORDS];

static inline volatile Records *player_records(PlayerPage *all,int page) { return (volatile Records *)all[page]; }
static inline volatile Extras *player_extras(PlayerPage *all,int page) { return (volatile Extras *)(all[page]+PLAYER_WORDS/4); }
static inline int player_now(PlayerPage *all) { return (int)player_extras(all,PLAYER_NOW)->player; }
/* While someone plays, the page at their place is an old one. */
static inline int player_page(PlayerPage *all,int player) { return player==player_now(all)?PLAYER_NOW:player; }
static inline int player_known(PlayerPage *all,int player) { return player==player_now(all) || all[player][0]==RECORD_MAGIC; }
/* The places of all players. Returns how many there are. */
static inline int player_list(PlayerPage *all,uint8_t *list) {
    int count=0;
    for(int i=0;i<PLAYERS_MOST;i++) if(player_known(all,i)) list[count++]=(uint8_t)i;
    return count;
}
/* A free place, or PLAYERS_MOST. */
static inline int player_free(PlayerPage *all) {
    int i=0;
    while(i<PLAYERS_MOST && player_known(all,i)) ++i;
    return i;
}
/* Whether anybody but this one has the name. */
static inline int player_taken(PlayerPage *all,const volatile char *name,int but) {
    for(int i=0;i<PLAYERS_MOST;i++) if(i!=but && player_known(all,i)) {
        const volatile char *other=player_extras(all,player_page(all,i))->name;
        int n=0;
        while(n<NAME_BYTES && name[n]==other[n]) ++n;
        if(n==NAME_BYTES) return 1;
    }
    return 0;
}
/* From now on this one plays. A free place gets an empty page, and record_open() does the rest. */
static inline void player_change(PlayerPage *all,int player) {
    int now=player_now(all), known=player_known(all,player);
    volatile Extras *extras=player_extras(all,PLAYER_NOW);
    if(player==now) return;
    for(int i=0;i<PLAYER_WORDS;i++) {
        all[now][i]=all[PLAYER_NOW][i];
        all[PLAYER_NOW][i]=known?all[player][i]:0;
    }
    extras_open(extras);
    extras->player=(unsigned)player;
}
/* Nobody can take away the page of the one who plays. */
static inline void player_drop(PlayerPage *all,int player) {
    if(player!=player_now(all)) for(int i=0;i<PLAYER_WORDS;i++) all[player][i]=0;
}
