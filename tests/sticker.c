/* SPDX-License-Identifier: Apache-2.0
 * Runs src/sticker.h on the PC for tests/test_stickers.py. The arguments are
 * what to do, the picture of the car or -, a sticker and the result. The input
 * has how bright colors show, 16 entries and then the pieces of the sticker. */
#include <stdio.h>
#include <string.h>
#include "skin.h"
#include "sticker.h"

static int whole(const char *name,const char *mode,void *data,size_t size) {
    FILE *f=fopen(name,mode);
    size_t done=!f?0:*mode=='r'?fread(data,1,size,f):fwrite(data,1,size,f);
    return f && !fclose(f)?(int)done:0;
}
int main(int argc,char **argv) {
    (void)skin_begin; (void)skin_open; (void)skin_tile; (void)skin_rest; /* Only for the picture below. */
    static uint32_t picture[SKIN_BYTES/4], sticker[SKIN_BYTES/16], pane[PANE_WIDE*PANE_HIGH/2];
    static StickerInks inks;
    uint32_t color[STICKER_ENTRIES], texel[STICKER_ENTRIES];
    unsigned bright, at, wide, high;
    if(argc==2 && !strcmp(argv[1],"save")) {
        /* Pairs of a place and what it gets, then all places and the layouts of the last three zones. */
        uint32_t kept[STICKER_WORDS]={0};
        while(scanf("%u %u",&at,&wide)==2) sticker_set(kept,(int)at,wide);
        for(int i=0;i<STICKER_BYTES;i++) printf("%u ",sticker_get(kept,i));
        for(int zone=0;zone<ZONES;zone++) printf("%d ",sticker_layout(kept,zone));
        return 0;
    }
    if(argc!=5 || scanf("%u",&bright)!=1) return 1;
    for(int i=0;i<STICKER_ENTRIES;i++) if(scanf("%x",color+i)!=1) return 1;
    if(!whole(argv[3],"rb",sticker,sizeof(sticker))) return 2;
    const uint32_t *in=sticker;
    if(!strcmp(argv[1],"pane")) {
        pane_open(texel,color);
        pane_put(texel,in,pane,PANE_WIDE*PANE_HIGH/STICKER_SPAN);
        return whole(argv[4],"wb",pane,sizeof(pane))!=sizeof(pane);
    }
    if(whole(argv[2],"rb",picture,sizeof(picture))!=sizeof(picture)) return 2;
    sticker_open(&inks,color,bright);
    while(scanf("%u %u %u",&at,&wide,&high)==3) for(;high;high--,at+=SKIN_SIDE/2,in+=wide) sticker_put(&inks,in,picture+at,(int)wide);
    return whole(argv[4],"wb",picture,sizeof(picture))!=sizeof(picture);
}
