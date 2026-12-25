/* SPDX-License-Identifier: Apache-2.0
 * The page with the list of the movies. Part of front.h. */
#pragma once

/* When a movie plays by itself, counted from one as in the names below, or zero. */
static int movie_place(int n) {
    if(n<MOVIES->intro) return 1;
    for(int i=0;i<HUB_FIRSTS;i++) if(MOVIES->first[i]==n+1) return 5+i;
    for(int i=0;i<HUB_SCENES;i++) for(int when=SCENE_BEFORE;when<=SCENE_LOST;when++) if(MOVIES->scene[i][when]==n+1) return 1+when;
    return 0;
}
/* A and D say whether it does, and Space plays it now. */
static void front_movies(int down) {
    if(down&512) movie_ask(front_row+1);
    else if(front_change(down) && movie_place(front_row)) EXTRAS->movies^=1u<<front_row;
}
static void front_draw_movies(void) {
    static const char *const places[]={"ONLY HERE","AT THE START","BEFORE THE RACE","AFTER A WIN","AFTER A LOSS","FIRST TIME IN THE SHOP",
        "BEFORE THE FIRST DRAG RACE","BEFORE THE FIRST DRIFT RACE"};
    int count=MOVIES->count, first=bound(front_row-SONG_LINES/2,0,bound(count-SONG_LINES,0,count)), shown=bound(count,0,SONG_LINES);
    h_shade(24,88,592,34+SONG_LINE*shown);
    for(int i=0;i<shown;i++) {
        int n=first+i, on=n==front_row, y=96+SONG_LINE*i, place=movie_place(n), off=place && (EXTRAS->movies>>n&1);
        const char *when=off?"OFF":places[place];
        if(on) {
            h_slash(30,y-3,572,21,0x123f58);
            h_slash(24,y-3,5,21,0x55eafa);
        }
        h_text(56,y,MOVIES->movie[n].title,on?H_WHITE:H_COOL);
        h_text(586-front_width(when),y,when,on && place?H_GOLD:off || !place?H_COOL:H_WHITE);
        if(on && place) {
            front_arrow(578-front_width(when),y+2,-1,0xffcb45);
            front_arrow(592,y+2,1,0xffcb45);
        }
    }
    int digits=count>9?2:1, slash=588-10*digits, below=100+SONG_LINE*shown, x=66+front_width("LENGTH");
    unsigned seconds=(MOVIES->movie[front_row].pictures+29u)/30;
    h_text(56,below,"LENGTH",H_COOL);
    h_number(x+10,below,seconds/60,1,H_WHITE);
    h_char(x+6,below,':',H_WHITE);
    h_number(x+36,below,seconds%60,2,H_WHITE);
    h_number(slash,below,(unsigned)front_row+1,front_row>8?2:1,H_WHITE);
    h_char(slash,below,'/',H_COOL);
    h_number(598,below,(unsigned)count,digits,H_COOL);
}
