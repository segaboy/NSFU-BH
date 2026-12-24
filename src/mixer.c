/* SPDX-License-Identifier: Apache-2.0
 * The sound program of board v21 on the Dreamcast's ARM7. It plays what the
 * race program has put on the desk of voices.h, unpacks the song that comes
 * from the disc, and plays the bass of music.py on the clock of the 68000.
 * Levels and pitches move in steps of two milliseconds, so that a new picture
 * does not click. */
#include "voices.h"
#include "xa.h"

#define WORD(a) (*(volatile uint32_t *)(a))
#define CHANNEL(n,r) WORD(0x800000u+0x80u*(n)+(r))
#define MAILBOX (*(volatile uint8_t *)0x802000u)
#define VOLUME WORD(0x802800u)
#define TIMER WORD(0x802890u)
#define LISTEN WORD(0x80280cu)     /* The channel whose place the next register shows, in samples. */
#define PLACE WORD(0x802814u)
#define DESK ((const volatile Desk *)SOUND_DESK)
#define REPORT ((volatile Report *)SOUND_REPORT)
#define IDLE() __asm__ volatile("swi 0" ::: "memory") /* The clock stands until the next sample. */

/* Who has which channel of the chip. Two are for the bass and two for the sides of a song. */
enum { BASS, MUSIC=2, LOOPS=4, ENGINE=LOOPS+SOUND_LOOPS, RIVALS=ENGINE+2*ENGINE_LOOPS, VOICES=RIVALS+SOUND_RIVALS,
       SHOTS=32, SHOT_CHANNELS=16 };
enum { STEP=88, GLIDE=16 };        /* Samples in a step, and the steps from one picture to the next. */
enum { RISE=1046, FALL=784 };      /* In a step, where 65,536 is full. Eight and six times in a second. */
enum { KEY=0x8000, KEY_ON=0xc000, READY=0x4000, LOOP=0x200, OPEN=0x20, SILENT=255 };

typedef struct {
    const Sound *sound;            /* What the channel plays. Without one it is free. */
    const SoundGroup *group;
    unsigned level, want;          /* How loud it is, and how loud it should be. */
    int pitch, goal, slope, steps; /* The same for the pitch, 16,384 as recorded. */
    unsigned pan, held[2];         /* What the chip has in its registers for the level and the pitch. */
} Voice;
static Voice voice[VOICES];
static const SoundGroup *shot_group[SHOT_CHANNELS];

static unsigned divide(unsigned a,unsigned b) {
    unsigned result=0, bit=1;
    if(!b) return 0;
    while(b<a && !(b>>31)) { b<<=1; bit<<=1; }
    for(;bit;bit>>=1,b>>=1) if(a>=b) { a-=b; result|=bit; }
    return result;
}
/* The register for a level. The chip counts down in steps of 0.375 dB, 16 for half the amplitude. */
static unsigned level_word(unsigned level) {
    static const uint8_t fine[17]={16,15,13,12,11,10,9,8,7,6,5,4,4,3,2,1,0};
    unsigned down=0;
    if(level<4) return SILENT<<8|OPEN;
    if(level>65535) level=65535;
    while(level<32768) { level<<=1; down+=16; }
    down+=fine[(level-32768+1024)>>11];
    return (down>SILENT?SILENT:down)<<8|OPEN;
}
/* The register for a pitch: an octave, and what is left of it in 1,024 steps. */
static unsigned pitch_word(unsigned pitch,unsigned rate) {
    unsigned step=pitch*rate, octave=0; /* 1<<29 for 44,100 samples a second. */
    if(step<1u<<21) step=1u<<21;
    for(;step>=1u<<30;step>>=1) ++octave;
    for(;step<1u<<29;step<<=1) --octave;
    return (octave&15)<<11|(step>>19&1023);
}

static void stop(unsigned channel) {
    CHANNEL(channel,0)=KEY;
}
static void start(unsigned channel,const SoundGroup *group,const Sound *sound,unsigned level,unsigned pitch,unsigned pan) {
    unsigned at=(unsigned)group+sound->at, loops=sound->start<sound->end;
    stop(channel);
    CHANNEL(channel,0x04)=at&0xffff;
    CHANNEL(channel,0x08)=loops?sound->start:0;
    CHANNEL(channel,0x0c)=sound->end;
    CHANNEL(channel,0x10)=31;      /* It starts at its level and keeps it. */
    CHANNEL(channel,0x14)=15<<10|29;
    CHANNEL(channel,0x18)=pitch;
    CHANNEL(channel,0x24)=15<<8|pan;
    CHANNEL(channel,0x28)=level;
    CHANNEL(channel,0)=KEY_ON|(loops?LOOP:0)|sound->format<<7|at>>16;
}

static const SoundGroup *group_of(unsigned number) {
    const SoundGroup *group=(const SoundGroup *)DESK->at[number];
    return number<SOUND_GROUPS && DESK->ready>>number&1 && group->magic==SOUND_MAGIC?group:0;
}
/* What a channel should play from now on. It fades out before it changes to another sound. */
static void play(unsigned channel,const SoundGroup *group,unsigned index,unsigned level,unsigned volume,unsigned pitch,unsigned pan) {
    Voice *v=voice+channel;
    const Sound *sound=group && index<group->count?group->sound+index:0;
    unsigned want=0;
    if(sound && sound->start<sound->end) want=level*(DESK->volume>>(8*volume)&255)*sound->level>>8;
    if(!v->sound) {
        if(!want) return;
        v->sound=sound;
        v->group=group;
        v->level=0;
        v->pitch=v->goal=(int)pitch;
        v->steps=0;
        v->pan=pan;
        v->held[0]=level_word(0);
        v->held[1]=pitch_word(pitch,sound->rate);
        start(channel,group,sound,v->held[0],v->held[1],pan);
        ++REPORT->voices;
    }
    if(v->sound!=sound) { v->want=0; return; }
    v->want=want;
    if(!want) return;              /* It keeps its pitch while it fades out. */
    v->goal=(int)pitch;
    v->slope=(v->goal-v->pitch)>>4;
    v->steps=GLIDE;
    if(pan!=v->pan) CHANNEL(channel,0x24)=15<<8|(v->pan=pan);
}

/* The loops of an engine were recorded at several speeds. The two around its speed share the sound. */
static void engine(void) {
    static const uint8_t part[17]={0,25,50,74,98,121,142,162,181,198,213,226,237,245,251,255,255}; /* A quarter of a sine. */
    const SoundGroup *group=group_of(GROUP_ENGINE);
    unsigned word=DESK->engine, speed=word&0xffff, gas=word>>16&255, level=word>>24;
    for(unsigned side=0;side<2;side++) {
        /* On the throttle the exhaust comes to the front. */
        unsigned loud=(side?38+(gas*44>>8):51+(gas*31>>8))*level>>8;
        const Sound *sound=group?group->sound+side*ENGINE_LOOPS:0;
        unsigned above=0, share=0;
        while(sound && above<ENGINE_LOOPS && sound[above].speed && sound[above].speed<=speed) ++above;
        if(above && above<ENGINE_LOOPS && sound[above].speed)
            share=divide((speed-sound[above-1].speed)<<4,sound[above].speed-sound[above-1].speed);
        else if(!above) share=16;
        for(unsigned i=0;i<ENGINE_LOOPS;i++) {
            unsigned heard=i==above?part[share]:i+1==above?part[16-share]:0;
            play(ENGINE+side*ENGINE_LOOPS+i,group,side*ENGINE_LOOPS+i,loud*heard>>8,VOLUME_ENGINE,
                 heard?divide(speed<<14,sound[i].speed):0,0);
        }
    }
}
/* Read the desk. The race program writes all of it before it counts the picture. */
static void take(void) {
    static unsigned shots;
    static const uint8_t place[SOUND_LOOPS][3]={{GROUP_COMMON,SOUND_WIND,VOLUME_EFFECTS},{GROUP_COMMON,SOUND_SCRAPE,VOLUME_EFFECTS},
        {GROUP_TYRES,SOUND_SIDE,VOLUME_TYRES},{GROUP_TYRES,SOUND_SPIN,VOLUME_TYRES},{GROUP_NITROUS,SOUND_BURN,VOLUME_EFFECTS}};
    const SoundGroup *group[SOUND_GROUPS];
    for(unsigned i=0;i<SOUND_GROUPS;i++) group[i]=group_of(i);
    /* The drive may write over a group that is no longer ready as soon as the report counts this picture. */
    for(unsigned c=LOOPS;c<VOICES;c++) {
        unsigned kept=0;
        for(unsigned i=0;i<SOUND_GROUPS;i++) kept|=voice[c].group==group[i];
        if(voice[c].sound && !kept) { stop(c); voice[c].sound=0; }
    }
    for(unsigned c=0;c<SHOT_CHANNELS;c++) {
        unsigned kept=0;
        for(unsigned i=0;i<SOUND_GROUPS;i++) kept|=shot_group[c]==group[i];
        if(shot_group[c] && !kept) { stop(SHOTS+c); shot_group[c]=0; }
    }
    for(unsigned i=0;i<SOUND_LOOPS;i++) {
        unsigned word=DESK->loop[i];
        play(LOOPS+i,group[place[i][0]],place[i][1],word>>16&255,place[i][2],word&0xffff,word>>24&31);
    }
    engine();
    for(unsigned i=0;i<SOUND_RIVALS;i++) {
        unsigned word=DESK->rival[i], family=word>>29;
        const SoundGroup *all=group[GROUP_RIVALS];
        play(RIVALS+i,all,family,word>>16&255,VOLUME_ENGINE,
             all && family<all->count?divide((word&0xffff)<<14,all->sound[family].speed):0,word>>24&31);
    }
    if(DESK->shots-shots>SOUND_SHOTS) shots=DESK->shots-SOUND_SHOTS;
    for(;shots!=DESK->shots;shots++) {
        unsigned word=DESK->shot[shots%SOUND_SHOTS], index=word&255, number=word>>8&255, channel=shots%SHOT_CHANNELS;
        const SoundGroup *from=number<SOUND_GROUPS?group[number]:0;
        const Sound *sound=from && index<from->count?from->sound+index:0;
        if(!sound || !sound->end) continue;
        unsigned volume=number==GROUP_ENGINE?VOLUME_ENGINE:VOLUME_EFFECTS;
        unsigned level=(word>>16&255)*(DESK->volume>>(8*volume)&255)*sound->level>>8;
        shot_group[channel]=from;
        start(SHOTS+channel,from,sound,level_word(level),pitch_word(16384,sound->rate),word>>24&31);
        ++REPORT->shots;
    }
}
/* Two milliseconds. */
static void move(void) {
    for(unsigned c=LOOPS;c<VOICES;c++) {
        Voice *v=voice+c;
        if(!v->sound) continue;
        if(v->level<v->want) v->level=v->want-v->level>RISE?v->level+RISE:v->want;
        else v->level=v->level-v->want>FALL?v->level-FALL:v->want;
        if(!v->level && !v->want) {
            stop(c);
            v->sound=0;
            continue;
        }
        if(v->steps) v->pitch=--v->steps?v->pitch+v->slope:v->goal;
        unsigned level=level_word(v->level), pitch=pitch_word((unsigned)v->pitch,v->sound->rate);
        if(level!=v->held[0]) CHANNEL(c,0x28)=v->held[0]=level;
        if(pitch!=v->held[1]) CHANNEL(c,0x18)=v->held[1]=pitch;
    }
}

/* The bass has two channels, which never stop. Each tick of its clock gives them another level and pitch. */
static void bass_open(void) {
    for(unsigned i=0;i<2;i++) {
        CHANNEL(BASS+i,0x04)=SOUND_WAVES+512*i;
        CHANNEL(BASS+i,0x08)=0;
        CHANNEL(BASS+i,0x0c)=256;
        CHANNEL(BASS+i,0x10)=31;
        CHANNEL(BASS+i,0x14)=15<<10|29;
        CHANNEL(BASS+i,0x24)=15<<8;
        CHANNEL(BASS+i,0x28)=SILENT<<8|OPEN;
        CHANNEL(BASS+i,0)=KEY_ON|LOOP;
    }
}
static void bass(unsigned tick) {
    const uint16_t *row=(const uint16_t *)SOUND_BASS+4*tick;
    for(unsigned i=0;i<2;i++) {
        CHANNEL(BASS+i,0x18)=row[2*i];
        CHANNEL(BASS+i,0x28)=row[2*i+1];
    }
}

/* Two channels play a ring of samples without an end, one for each side. The song in it changes, but they go on. Both
 * start with the same command, so they stay together. */
static struct {
    unsigned song;                 /* What the ring holds, as Desk.song counts. */
    unsigned taken, pair;          /* The sectors that are unpacked, and the pairs of frames of the next one. */
    unsigned at;                   /* The next sample of the ring. */
    unsigned level, held;          /* How loud it is, and the same as the register of the chip has it. */
    int past[2][2];
} song;
enum { SONG_LEAD=1024, SONG_FULL=SONG_SAMPLES-4*XA_FRAME, SONG_FADE=256 };

static void song_open(void) {
    static const unsigned place[2]={SOUND_LEFT,SOUND_RIGHT};
    for(unsigned i=0;i<2;i++) {
        CHANNEL(MUSIC+i,0x04)=place[i]&0xffff;
        CHANNEL(MUSIC+i,0x08)=0;
        CHANNEL(MUSIC+i,0x0c)=SONG_SAMPLES;
        CHANNEL(MUSIC+i,0x10)=31;
        CHANNEL(MUSIC+i,0x14)=15<<10|29;
        CHANNEL(MUSIC+i,0x18)=15<<11; /* An octave lower: 22,050 samples a second. */
        CHANNEL(MUSIC+i,0x24)=15<<8|(i?15:31);
        CHANNEL(MUSIC+i,0x28)=SILENT<<8|OPEN;
        CHANNEL(MUSIC+i,0)=(i?KEY_ON:READY)|LOOP|place[i]>>16;
    }
    LISTEN=MUSIC<<8;
}
/* The next frames of the song, or silence where it has none. This takes about five samples of time. */
static void song_unpack(void) {
    unsigned ahead;
    if(song.song!=DESK->song && !song.level) {
        /* The old one has faded out. The new one starts shortly behind what the chip plays now. */
        song.song=DESK->song;
        song.taken=song.pair=0;
        song.at=(divide(PLACE,XA_FRAME)+2)*XA_FRAME;
        if(song.at>=SONG_SAMPLES) song.at-=SONG_SAMPLES;
        REPORT->taken=REPORT->empty=0;
        REPORT->song=song.song;    /* The drive may write over the sectors now. */
    }
    ahead=song.at+SONG_SAMPLES-PLACE;
    if(ahead>=SONG_SAMPLES) ahead-=SONG_SAMPLES;
    int16_t *to[2]={(int16_t *)SOUND_LEFT+song.at,(int16_t *)SOUND_RIGHT+song.at};
    if(song.song==DESK->song && (int)(DESK->packed-song.taken)>0) {
        const uint8_t *sector=(const uint8_t *)SOUND_SONG+song.taken%SONG_RING*XA_SECTOR;
        if(ahead>SONG_FULL) return;
        if(song.taken+song.pair) REPORT->gaps+=REPORT->empty;
        if(!song.pair) xa_open(sector,song.past);
        for(unsigned i=0;i<2;i++) xa_frame(sector+XA_HEAD+XA_BYTES*(2*song.pair+i),song.past[i],to[i]);
        if(++song.pair==XA_PAIRS) {
            song.pair=0;
            REPORT->taken=++song.taken;
        }
        REPORT->empty=0;
    } else {
        if(ahead>SONG_LEAD) return;
        for(unsigned i=0;i<XA_FRAME;i++) to[0][i]=to[1][i]=0;
        ++REPORT->empty;
    }
    song.at+=XA_FRAME;
    if(song.at==SONG_SAMPLES) song.at=0;
}
/* It rises while the silence before its first sample is heard, and fades out in a fifth of a second. */
static void song_move(void) {
    unsigned want=song.song==DESK->song && song.taken+song.pair?DESK->music:0;
    if(song.level<want) song.level=want-song.level>4*RISE?song.level+4*RISE:want;
    else song.level=song.level-want>SONG_FADE?song.level-SONG_FADE:want;
    unsigned level=level_word(song.level);
    if(level==song.held) return;
    song.held=level;
    for(unsigned i=0;i<2;i++) CHANNEL(MUSIC+i,0x28)=level;
}

__attribute__((section(".boot"),noreturn))
void boot(void) {
    unsigned clock=0, frame=0;
    uint8_t moved=0;               /* The timer counts samples, and 256 of them take six milliseconds. */
    VOLUME=15;
    TIMER=0;
    bass_open();
    song_open();
    for(;;) {
        unsigned tick=MAILBOX;
        if(tick!=clock) {
            clock=tick;
            bass(clock);
            MAILBOX=(uint8_t)clock; /* The 68000 waits for this. */
        }
        if(DESK->frame!=frame) {
            frame=DESK->frame;
            take();
            REPORT->frame=frame;
        }
        song_unpack();
        unsigned past=(uint8_t)(TIMER-moved);
        if(past>REPORT->longest) REPORT->longest=past;
        if(past>=STEP) {
            moved+=STEP;
            move();
            song_move();
        } else for(int i=0;i<4;i++) IDLE();
    }
}
