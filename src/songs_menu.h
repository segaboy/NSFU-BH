/* SPDX-License-Identifier: Apache-2.0
 * The page for the sound with its volumes, the list of the songs, and the
 * name of a song when it starts. Part of front.h. */
#pragma once

enum { SONG_LINES=13, SONG_LINE=22 };    /* What the list shows at once, and how far its lines are apart. */
static const char *const volume_name[11]={"0","1","2","3","4","5","6","7","8","9","10"};
static const uint8_t volume_row[SOUND_ROWS-SOUND_VOLUMES]={VOLUME_MUSIC,VOLUME_EFFECTS,VOLUME_ENGINE,VOLUME_TYRES,VOLUME_MOVIES};

/* The rows of the page behind the music and its list are the volumes. */
static void front_sound(int down) {
    int step=front_change(down);
    if(front_row==SOUND_SONGS) {
        if(!(down&512) || !songs_here()) return;
        front_page=PAGE_SONGS;
        front_row=HUB->song?(int)HUB->song-1:0;
        return;
    }
    if(down&512) step=1;
    if(!step) return;
    if(front_row==SOUND_MUSIC) {
        int from=music_from();
        do from=front_wrap(from+step,3); while(from==MUSIC_SONGS && !songs_here());
        RECORDS->options=(RECORDS->options&~(unsigned)(OPTION_TUNE|OPTION_QUIET))|(from==MUSIC_TUNE?OPTION_TUNE:from==MUSIC_NONE?OPTION_QUIET:0);
        return;
    }
    int which=volume_row[front_row-SOUND_VOLUMES];
    volume_set(which,bound(volume_get(which)+step,0,10));
    volumes_open();
}
/* A and D say where a song plays, and Space plays it now. */
static void front_songs(int down) {
    int step=front_change(down);
    if(step) {
        song_turn(front_row,step);
        if(!HUB->song) HUB->song_place=0; /* It was quiet. Now there may be one. */
    } else if(down&512) {
        RECORDS->options&=~(unsigned)(OPTION_TUNE|OPTION_QUIET);
        song_pick(front_row+1,SONG_MENU);
    }
}

/* ------------------------------------------------------------- drawing --- */

static void front_draw_sound(void) {
    static const char *const from[]={"FROM THE DISC","GRID LIGHTS","OFF"};
    static const char *const hint[]={"SONGS IN MENU AND RACES","THE TUNE OF THIS GAME","NO MUSIC"};
    static const char *const label[]={"SONGS","EFFECTS","ENGINE","TIRES","MOVIES"};
    int music=music_from();
    front_line(SOUND_MUSIC,"MUSIC",from[music],0);
    front_line(SOUND_SONGS,"SONG LIST",songs_here()?0:"NOT ON THIS DISC",1);
    for(int i=0;i<SOUND_ROWS-SOUND_VOLUMES;i++) {
        int row=SOUND_VOLUMES+i, volume=volume_get(volume_row[i]), y=front_top+front_pitch*row;
        front_line(row,label[i],volume_name[volume],0);
        for(int k=0;k<10;k++) h_line(150+9*k,y+12-k,6,k+3,k<volume?0x55eafa:0x24384f);
    }
    h_text(46,front_top+front_pitch*SOUND_ROWS+4,front_row==SOUND_MUSIC?hint[music]:front_row==SOUND_SONGS?"WHERE EACH SONG PLAYS":"HOW LOUD IT IS",H_COOL);
}
static void front_draw_songs(void) {
    static const char *const place[]={"OFF","MENU","RACES","EVERYWHERE"};
    int count=SONGS->count, first=bound(front_row-SONG_LINES/2,0,bound(count-SONG_LINES,0,count)), shown=bound(count,0,SONG_LINES);
    h_shade(24,88,592,34+SONG_LINE*shown);
    for(int i=0;i<shown;i++) {
        int n=first+i, on=n==front_row, y=96+SONG_LINE*i, where=song_mode(n);
        if(on) {
            h_slash(30,y-3,572,21,0x123f58);
            h_slash(24,y-3,5,21,0x55eafa);
        }
        if((unsigned)n+1==HUB->song) tri(rawxy(38,y+2),rawxy(46,y+7),rawxy(38,y+12),0xffcb45);
        h_text(56,y,SONGS->song[n].title,on?H_WHITE:H_COOL);
        h_text(586-front_width(place[where]),y,place[where],on?H_GOLD:where?H_WHITE:H_COOL);
        if(on) {
            front_arrow(578-front_width(place[where]),y+2,-1,0xffcb45);
            front_arrow(592,y+2,1,0xffcb45);
        }
    }
    int digits=count>9?2:1, slash=588-10*digits, below=100+SONG_LINE*shown;
    h_text(56,below,SONGS->song[front_row].artist,H_WHITE);
    h_number(slash,below,(unsigned)front_row+1,front_row>8?2:1,H_WHITE);
    h_char(slash,below,'/',H_COOL);
    h_number(598,below,(unsigned)count,digits,H_COOL);
}
/* When a song starts, its name comes in from the side, stays for five seconds and leaves again. In the menu it has a line
 * below everything else, because the car covers any letters. */
static void song_draw(void) {
    unsigned shown=HUB->song_shown;
    if(!HUB->song || !shown || shown>=SONG_TITLE || !song_named()) return;
    const char *title=SONGS->song[HUB->song-1].title, *artist=SONGS->song[HUB->song-1].artist;
    int race=JOB->phase, wide=front_width(title), other=front_width(artist);
    int away=shown<8?8-(int)shown:shown>SONG_TITLE-8?(int)shown-(SONG_TITLE-8):0, size;
    size=race?26+(wide>other?wide:other):42+wide+other;
    away=away*away*(size+20)>>6;
    int x=race?14-away:626-size+away, y=race?178:454;
    h_shade(x,y,size,race?42:22);
    h_line(race?x:x+size-4,y,4,race?42:22,0x55eafa);
    h_text(x+12,y+4,title,H_WHITE);
    h_text(race?x+12:x+28+wide,race?y+22:y+4,artist,H_COOL);
}
