/* SPDX-License-Identifier: Apache-2.0
 * The movies of board v22: when the game starts, before and after some races
 * of the career, and on a page of the menu. Which one belongs where is as in
 * Michael Malura's re-nfsu, movie_names.cpp and post_race.cpp. See NOTICE.
 * A movie takes the place of the menu. The drive brings it into the memory of
 * the PlayStation. There movie.py unpacks it and puts the pictures into the
 * video memory, and this side shows each one when its time has come. Its
 * sound goes the way of a song, so mixer.c plays both. */
#pragma once
#include "movie.h"

#define FILM ((volatile MovieDesk *)(0x1c000000u+MOVIE_DESK)) /* The ARM60 sees all of the PlayStation's memory here. */
#define movies_here() (hub_live() && HUB_DISC->movies.sectors && MOVIES->magic==MOVIES_MAGIC)
#define MOVIE (MOVIES->movie+(movie.list&255)-1)
enum { MOVIE_NOT, MOVIE_FADES, MOVIE_STARTS, MOVIE_PLAYS, MOVIE_STOPS };
enum { MOVIE_READ=32, MOVIE_SECTORS=MOVIE_RING_BYTES/XA_SECTOR, /* In one read, which takes 16 milliseconds, and in the ring. */
       MOVIE_AHEAD=8,              /* The sectors of sound that it begins with, 0.7 seconds, */
       MOVIE_CALM=5,               /* and for how many pictures of the menu it gets ready at least. */
       MOVIE_PATIENCE=90 };        /* The pictures until it is given up if it does not begin. */
enum { SCENE_BEFORE=1, SCENE_WON, SCENE_LOST };    /* In HubMovies.scene, */
enum { FIRST_SHOP, FIRST_DRAG, FIRST_DRIFT };      /* and in HubMovies.first. */

static struct {
    int step, pictures;            /* What happens now, and for how many pictures already. */
    unsigned list;                 /* The movies to come, eight bits for each, counted from one. The lowest one plays. */
    unsigned fed, sound;           /* The sectors of its pictures and of its sound that the drive has read, */
    unsigned busy, hears;          /* those on their way, and whether they are sound. */
    int tries;
} movie;
static void front_fetch(void);

/* -------------------------------------------------- what plays and when -- */

/* This one comes behind those that wait already. Zero is none. */
static void movie_ask(int n) {
    if(!n || !movies_here()) return;
    for(int at=0;at<32;at+=8) if(!(movie.list>>at&255)) {
        movie.list|=(unsigned)n<<at;
        break;
    }
    if(movie.step) return;
    movie.step=MOVIE_FADES;
    movie.pictures=0;
    car_hidden=1;
    song_start(0,0);
}
/* The same, but the player may have turned this one off. */
static void movie_wish(int n) { if(n && !(EXTRAS->movies>>(n-1)&1)) movie_ask(n); }
/* The first program of a game that is not a test begins with these. */
static void movies_intro(void) {
    if(HUB->boots || !HUB->intro || !movies_here()) return;
    for(int i=0;i<MOVIES->intro;i++) movie_wish(i+1);
}
/* What belongs to an event of the career. */
static void movies_scene(unsigned event,int when) {
    if(movies_here()) for(int i=0;i<HUB_SCENES;i++) if(MOVIES->scene[i][0]==event) movie_wish(MOVIES->scene[i][when]);
}
/* What each career shows only once: at the first visit to the shop, and before the first race of a kind. */
static void movies_first(int which) {
    int n=movies_here()?MOVIES->first[which]:0;
    if(!n || EXTRAS->seen>>(n-1)&1) return;
    EXTRAS->seen|=1u<<(n-1);
    unsaved=1;
    movie_wish(n);
}

/* ------------------------------------------------------------ playing ---- */

/* Take what the drive has brought, and send it for more. It reads at most once in every picture, which is three times
 * what the largest movie needs. */
static void movie_feed(int more) {
    if(movie.busy) {
        unsigned error=hub_result();
        if(error==HUB_PENDING) return;
        if(error) {
            if(++movie.tries>=3) HUB->error=error;
        } else {
            movie.tries=0;
            if(movie.hears) movie.sound+=movie.busy;
            else movie.fed+=movie.busy;
            FILM->fed=movie.fed*XA_SECTOR;
            if(FILM->shown) DESK->packed=movie.sound;
        }
        movie.busy=0;
    }
    if(!more || movie.tries>=3 || hub_result()==HUB_PENDING) return;
    /* The first pictures, then enough of the sound, and from there on whatever is short. */
    int waiting=(int)(movie.sound-REPORT->taken), lacks=MOVIE->sounds-(int)movie.sound, left=(int)(MOVIE->sectors-movie.fed);
    int room=MOVIE_SECTORS-(int)(movie.fed-FILM->used/XA_SECTOR);
    movie.hears=lacks>0 && movie.fed && waiting<=(left>0 && room>=MOVIE_READ?SONG_LOW:SONG_RING-SONG_READ);
    if(movie.hears) {
        HubLoad load={MOVIE->sound+movie.sound,(unsigned)bound(lacks,0,SONG_READ),MOVIES->sound,SOUND_SONG+movie.sound%SONG_RING*XA_SECTOR};
        movie.busy=load.sectors;
        hub_start(&load,load.target,load.offset);
    } else if(left>0 && room>=MOVIE_READ) {
        HubLoad load={MOVIE->lba+movie.fed,(unsigned)bound(left,0,MOVIE_READ),MOVIES->target,MOVIE_RING+movie.fed%MOVIE_SECTORS*XA_SECTOR};
        movie.busy=load.sectors;
        hub_start(&load,load.target,load.offset);
    }
}
/* The two pages of the PS1's GPU turn black, and the player on the R3000A gets its work. */
static void movie_open(void) {
    unsigned columns=MOVIE->columns, rows=MOVIE->rows;
    GP0=0x02000000; GP0=0; GP0=rawxy(480,480);
    GP1=0x08000011;                /* 320 by 240 in 16.7 million colors. */
    GP1=0x05000000|240<<10;        /* The first picture comes to the upper page. */
    movie.step=MOVIE_STARTS;
    movie.pictures=movie.tries=0;
    movie.fed=movie.sound=0;
    FILM->fed=FILM->shown=FILM->used=FILM->ready=0;
    FILM->count=MOVIE->pictures;
    FILM->squares=columns*rows;
    FILM->columns=columns;
    FILM->sliced=6*rows;
    FILM->whole=6*rows*columns;
    FILM->corner=(20-columns)*12|(15-rows)<<19;    /* In the middle. Two pixels take three columns of the video memory. */
    FILM->size=24|rows<<20;
    FILM->blocks=16|rows*12<<16;
    DESK->music=(MOVIE->level*song_loud[0]>>8)*volume_byte(VOLUME_MOVIES);
    FENCE();
    FILM->want=1;
}
/* The end of a movie, or the player has seen enough of it. */
static void movie_stop(void) {
    FILM->want=0;
    movie.step=MOVIE_STOPS;
    movie.pictures=0;
    song_start(0,0);
}
/* In place of the menu, once in every picture. Zero is the time for the menu. */
static int movie_update(int down) {
    if(!movie.step) return 0;
    ++movie.pictures;
    if(movie.step==MOVIE_FADES) {
        /* The menu ends what it reads or writes, the song fades out, and all other voices fall silent. Behind this
         * nobody may ask the workers for anything, because the player is one of them. */
        if(movie.pictures==1) mute();
        if(down) movie.list>>=8;
        if(!movie.list) { movie.step=MOVIE_NOT; return 1; }
        front_fetch();
        if(front_reading || songs_busy() || hub_result()==HUB_PENDING || REPORT->song!=DESK->song) return 1;
        movie_open();
    }
    movie_feed(movie.step!=MOVIE_STOPS);
    if(movie.step==MOVIE_STARTS) {
        /* The first picture waits in the video memory. The second one follows it there, so give that some time. */
        unsigned sound=MOVIE->sounds<MOVIE_AHEAD?MOVIE->sounds:MOVIE_AHEAD;
        if(FILM->ready && movie.sound>=sound && movie.pictures>=MOVIE_CALM) movie.step=MOVIE_PLAYS;
        else if(down || movie.tries>=3 || movie.pictures>=MOVIE_PATIENCE) movie_stop();
    } else if(movie.step==MOVIE_PLAYS) {
        int silent=!MOVIE->sounds || (REPORT->taken>=MOVIE->sounds && REPORT->empty>=SONG_ENDED);
        if(down || movie.tries>=3 || (FILM->shown==MOVIE->pictures && silent)) movie_stop();
    }
    if(movie.step!=MOVIE_STOPS || FILM->works || movie.busy || REPORT->song!=DESK->song) return 1;
    movie.list>>=8;
    if(movie.list) { movie_open(); return 1; }
    GP1=0x08000027;                /* The picture of the menu. */
    GP1=0x05000000;
    movie.step=MOVIE_NOT;
    return 0;
}
/* The time for the next picture has come. The sound begins together with the first one. */
static void movie_flip(void) {
    if(movie.step!=MOVIE_PLAYS) return; /* Board v19 has no window to the desk. */
    unsigned shown=FILM->shown;
    if(shown==MOVIE->pictures) return;
    if(FILM->ready==shown) { ++FILM->late; return; }
    GP1=0x05000000|(shown&1?240u<<10:0);
    FILM->shown=shown+1;
    if(!shown) DESK->packed=movie.sound;
}
