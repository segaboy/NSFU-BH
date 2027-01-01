/* SPDX-License-Identifier: Apache-2.0
 * What the player sets on the options page. profile.h keeps it on the save
 * page. Zero is the game as it comes, so an old save file changes nothing.
 */
#pragma once
#include <stdint.h>

enum { OPTION_LEVER=1, OPTION_MILES=2, OPTION_NO_MAP=4, OPTION_NO_PLACES=8, OPTION_NO_MIRROR=16, OPTION_CLOSE=32,
       OPTION_TUNE=64, OPTION_QUIET=128, /* The port's own tune in place of the songs, or no music at all. */
       OPTION_BUMPER=256, OPTION_STILL=512, /* A gamepad does not vibrate. */
       /* Further instruments that stay away: the dial with all around it, the place, the laps with the clock and the way to go,
        * the gates, and the style points. The warnings always come. */
       OPTION_NO_GAUGES=1024, OPTION_NO_POSITION=2048, OPTION_NO_LAPS=4096, OPTION_NO_SPLITS=8192, OPTION_NO_STYLE=16384,
       OPTION_SHARP=32768, /* No blur at speed. */
       OPTION_JUMPS=65536*3, /* Which jumps the camera at the roadside shows, as the distance to the usual ones. */
       OPTION_ALL=262143 };

/* The cameras for driving. The one at the bumper goes before the close one. */
enum { CAMERA_FAR, CAMERA_CLOSE, CAMERA_BUMPER, CAMERAS };
static inline int camera_choice(unsigned options) {
    return options&OPTION_BUMPER?CAMERA_BUMPER:options&OPTION_CLOSE?CAMERA_CLOSE:CAMERA_FAR;
}
static inline unsigned camera_turn(unsigned options,int step) {
    int next=(camera_choice(options)+CAMERAS+step)%CAMERAS;
    options&=~(unsigned)(OPTION_CLOSE|OPTION_BUMPER);
    return options|(next==CAMERA_CLOSE?OPTION_CLOSE:next==CAMERA_BUMPER?OPTION_BUMPER:0);
}

/* Which jumps have a camera of their own, from none to the short ones. */
enum { JUMPS_NONE, JUMPS_LONG, JUMPS_USUAL, JUMPS_SHORT, JUMPS_CHOICES };
static inline int jumps_choice(unsigned options) { return (int)(JUMPS_USUAL+options/65536)&3; }
static inline unsigned jumps_turn(unsigned options,int step) {
    return (options&~(unsigned)OPTION_JUMPS)|((unsigned)((int)(options/65536)+step)&3u)*65536u;
}

/* The buttons for driving, in the order of the controls page. Pause and
 * restart stay where they are, and the menus always read the usual keys. Only
 * the menu's board has the last four. */
enum { KEY_GAS, KEY_BRAKE, KEY_LEFT, KEY_RIGHT, KEY_NITROUS, KEY_RESCUE, KEY_UP, KEY_DOWN,
       KEY_HAND, KEY_BACK, KEY_CAMERA, KEY_DISPLAY, KEYS };
enum { PRESS_HAND=1024, PRESS_BACK=2048, PRESS_CAMERA=4096, PRESS_DISPLAY=8192 };
static const uint16_t key_button[KEYS]={1,2,4,8,128,512,32,16,PRESS_HAND,PRESS_BACK,PRESS_CAMERA,PRESS_DISPLAY};
/* Four bits for each action, with the place of its key in this list. The save has the first eight actions in one word and the
 * others in another one. A word that is zero stands for the usual keys of its actions. */
typedef struct { unsigned word[2]; } KeyMap;
static const KeyMap keys_usual={{0x76543210u,0xba98u}};

static inline int key_for(KeyMap map,int action) {
    unsigned word=map.word[action>>3];
    return (int)((word?word:keys_usual.word[action>>3])>>(4*(action&7))&15);
}
static inline int keys_valid(KeyMap map) {
    unsigned seen=map.word[1]&~0xffffu;
    for (int i=0;i<KEYS;i++) seen|=1u<<key_for(map,i);
    return seen==(1u<<KEYS)-1;
}
/* Give an action another key. The action that had it takes over the old one. */
static inline KeyMap key_give(KeyMap map,int action,int key) {
    unsigned swap=(unsigned)(key_for(map,action)^key);
    int other=0;
    while (other<KEYS-1 && key_for(map,other)!=key) ++other;
    for (int i=0;i<2;i++) if (!map.word[i]) map.word[i]=keys_usual.word[i];
    map.word[action>>3]^=swap<<(4*(action&7));
    map.word[other>>3]^=swap<<(4*(other&7));
    for (int i=0;i<2;i++) if (map.word[i]==keys_usual.word[i]) map.word[i]=0;
    return map;
}
/* What the pressed keys mean in a race. */
static inline int keys_mean(KeyMap map,int pressed) {
    if (!(map.word[0]|map.word[1])) return pressed;
    int means=pressed&(64|256);
    for (int i=0;i<KEYS;i++) if (pressed&key_button[key_for(map,i)]) means|=key_button[i];
    return means;
}
/* How far a gamepad moves the key of an action, in Q8, or zero for a key that has no way of its own or rests. The word is what
 * the ARM60 of board v21 reads: the stick to the right and up, then the left and the right trigger, a byte for each. The pad
 * also holds the usual keys of these four actions, so whoever gives one of them away gives its stick or trigger away as well. */
static inline int key_travel(KeyMap map,int action,unsigned axes) {
    int key=key_for(map,action), side=(int)(axes&255), far=0;
    if (side>127) side-=256;
    if (key==KEY_GAS) far=(int)(axes>>24)*257+128;
    if (key==KEY_BRAKE) far=(int)(axes>>16&255)*257+128;
    /* Not every stick reaches its end. */
    if (key==KEY_LEFT && side<0) far=-side*546+128;
    if (key==KEY_RIGHT && side>0) far=side*546+128;
    return far>>8>256?256:far>>8;
}
static inline int in_miles(int kmh) { return (kmh*159+128)>>8; }
