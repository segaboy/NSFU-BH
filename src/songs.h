/* SPDX-License-Identifier: Apache-2.0
 * The music of board v21: the songs of the PC game from the disc, or the
 * port's own tune. The rules are an adaptation of Michael Malura's re-nfsu
 * playlist.cpp, music_player.cpp and song_chyron. See NOTICE.
 * A song plays once, and the next one of the list that is meant for this
 * place follows. So does a new place. The menu and the races each have their
 * own turn in the list, and the save file keeps both.
 * The drive brings the sectors in small pieces between everything else that
 * it reads, and mixer.c unpacks them. What is on its way is in the session,
 * so a song goes on while another race program loads. */
#pragma once

#define songs_here() (HUB_DISC->songs.sectors && SONGS->magic==SONGS_MAGIC)
enum { SONG_OFF, SONG_MENU, SONG_RACE, SONG_ALL }; /* Where a song may play. */
enum { MUSIC_SONGS, MUSIC_TUNE, MUSIC_NONE };
enum { SONG_READ=16,               /* The sectors in one read, which takes 12 milliseconds. */
       SONG_LOW=32,                /* With less in memory, three seconds, the menu lets them go first. */
       SONG_ENDED=40,              /* The frames of silence behind its last sample. */
       SONG_TITLE=156 };           /* How many pictures show its name. */
#define SONG_STALE (1u<<31)        /* In HUB->song_busy: the drive still reads for the last song. */
enum { VOLUME_MOVIES=VOLUME_MUSIC+1 }; /* Behind those of voices.h. The movies come out where the songs do. */
static const uint8_t song_loud[2]={176,103}; /* In the menu and in a race, where the engine has to come through. */
static unsigned song_tries, song_lost; /* The reads that failed since the last good one, and the songs because of them. */

/* A volume goes from zero to ten. What is saved is its distance to the usual one, nine. */
static int volume_get(int which) {
    int change=(int)(EXTRAS->volumes>>(4*which)&15);
    return bound(9+change-(change>1?16:0),0,10);
}
static void volume_set(int which,int volume) {
    EXTRAS->volumes=(EXTRAS->volumes&~(15u<<(4*which)))|(unsigned)((volume-9)&15)<<(4*which);
}
/* The PC game starts with 0.9 for each volume, times 0.9 for all. 0.8 of that leaves room for the tune. */
static unsigned volume_byte(int which) {
    int volume=volume_get(which);
    return volume?(unsigned)volume*18+3:0;
}
static void volumes_open(void) {
    unsigned all=0;
    for(int i=0;i<4;i++) all|=volume_byte(i)<<(8*i);
    DESK->volume=all;
}

static int music_from(void) {
    return option(OPTION_QUIET)?MUSIC_NONE:option(OPTION_TUNE) || !songs_here()?MUSIC_TUNE:MUSIC_SONGS;
}
/* Before the other processors get their first command, so that the tune does not begin only to stop. */
static void songs_open(void) {
    volumes_open();
    resting=music_from()!=MUSIC_TUNE;
}
/* Where a song plays: at first either in the menu or in the races, and then where the player wants it. */
static int song_mode(int n) {
    return (n<SONGS->menu?SONG_RACE:SONG_MENU)^(int)(EXTRAS->songs[n>>4]>>(2*(n&15))&3);
}
static void song_turn(int n,int step) { EXTRAS->songs[n>>4]^=(unsigned)(song_mode(n)^((song_mode(n)+step)&3))<<(2*(n&15)); }

/* Another song, counted from one, or none. The ARM7 fades out the one before it. */
static void song_start(int n,int place) {
    HUB->song=(unsigned)n;
    HUB->song_place=(unsigned)place;
    HUB->song_fed=HUB->song_shown=0;
    if(HUB->song_busy) HUB->song_busy=SONG_STALE;
    song_tries=0;
    DESK->packed=0;
    FENCE();
    ++DESK->song;
}
/* The same, and the list goes on behind it. */
static void song_pick(int n,int place) {
    int side=place==SONG_RACE?8:0;
    EXTRAS->turns=(EXTRAS->turns&~(255u<<side))|(unsigned)n<<side;
    song_start(n,place);
}
/* The next one of the list for this place. */
static void song_next(int place) {
    int count=SONGS->count, n=(int)(EXTRAS->turns>>(place==SONG_RACE?8:0)&255);
    for(int i=0;i<count;i++) {
        if(n>=count) n=0;
        if(song_mode(n++)&place) {
            song_pick(n,place);
            return;
        }
    }
    song_start(0,place);
}
/* Whether the drive reads for the music. This also takes what has arrived, so nobody else may ask for a result before. */
static int songs_busy(void) {
    unsigned busy=HUB->song_busy, error;
    if(!busy) return 0;
    error=hub_result();
    if(error==HUB_PENDING) return 1;
    HUB->song_busy=0;
    if(busy==SONG_STALE) return 0;
    if(!error) {
        song_tries=song_lost=0;
        HUB->song_fed+=busy;
        DESK->packed=HUB->song_fed;
    } else if(++song_tries>=3) {
        /* Another song may be fine. If none is, it stays quiet until the next place. */
        HUB->error=error;
        if(++song_lost<SONGS->count) song_next((int)HUB->song_place);
        else song_start(0,(int)HUB->song_place);
    }
    return 0;
}
/* The sectors of the song that the next read should bring. There are none while the ring is full or belongs to another song. */
static int songs_want(int most) {
    if(!songs_here() || !HUB->song || HUB->song_busy || REPORT->song!=DESK->song) return 0;
    int waiting=(int)(HUB->song_fed-REPORT->taken), left=SONGS->song[HUB->song-1].sectors-(int)HUB->song_fed;
    return waiting>most?0:left<SONG_READ?left:SONG_READ;
}
#define songs_hungry() (songs_want(SONG_LOW)>0)

/* The name of a song waits while the countdown, a pause or the results need its place. */
#define song_named() (!JOB->phase || JOB->phase==2)
/* Once in every picture, behind everything else that may ask the drive for something. */
static void songs_play(void) {
    int place=JOB->phase?SONG_RACE:SONG_MENU, from;
    if(!hub_live()) return;
    from=music_from();
    resting=from!=MUSIC_TUNE;
    if(!songs_here()) return;
    if(HUB->song_shown<SONG_TITLE && song_named()) ++HUB->song_shown;
    songs_busy();
    if(from!=MUSIC_SONGS) {
        if(HUB->song_place) song_start(0,0);
        return;
    }
    if(HUB->song_place!=(unsigned)place) {
        song_lost=0;
        song_next(place);
    } else if(HUB->song && REPORT->song==DESK->song && REPORT->taken>=SONGS->song[HUB->song-1].sectors && REPORT->empty>=SONG_ENDED)
        song_next(place);
    if(!HUB->song) return;
    DESK->music=(SONGS->song[HUB->song-1].level*song_loud[place==SONG_RACE]>>8)*volume_byte(VOLUME_MUSIC);
    int count=songs_want(SONG_RING-SONG_READ);
    if(count<1 || front_reading || hub_result()==HUB_PENDING) return;
    HubLoad load={SONGS->song[HUB->song-1].lba+HUB->song_fed,(unsigned)count,SONGS->target,SOUND_SONG+HUB->song_fed%SONG_RING*XA_SECTOR};
    HUB->song_busy=(unsigned)count;
    hub_start(&load,load.target,load.offset);
}
