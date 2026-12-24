/* SPDX-License-Identifier: Apache-2.0
 * Runs src/skin.h on the PC for tests/test_skins.py. The first argument
 * receives the picture. The input has the paint and how bright other colors
 * show in it. Then come the layers: a file and three inks for each. */
#include <stdio.h>
#include <stdlib.h>
#include "skin.h"

int main(int argc,char **argv) {
    static union { SkinLayer layer; uint32_t words[(sizeof(SkinLayer)+128*SKIN_TILES)/4]; } file;
    static uint32_t picture[SKIN_BYTES/4];
    static SkinMixer mixer;
    char name[1024];
    uint32_t paint,ink[SKIN_INKS];
    unsigned bright;
    long cost=0;
    if(argc!=2 || scanf("%x %u",&paint,&bright)!=2) return 1;
    skin_begin(&mixer,paint);
    while(scanf("%1023s %x %x %x",name,ink,ink+1,ink+2)==4) {
        FILE *f=fopen(name,"rb");
        size_t size=f?fread(&file,1,sizeof(file),f):0;
        if(f) fclose(f);
        if(size<sizeof(SkinLayer) || file.layer.magic!=SKIN_MAGIC) return 2;
        skin_open(&mixer,&file.layer,paint,ink,bright);
        for(unsigned i=0;i<SKIN_TILES;i++) cost+=skin_tile(&mixer,&file.layer,i,picture);
    }
    for(unsigned i=0;i<SKIN_TILES;i++) cost+=skin_rest(&mixer,i,picture);
    printf("%ld\n",cost);
    FILE *f=fopen(argv[1],"wb");
    return !f || fwrite(picture,1,sizeof(picture),f)!=sizeof(picture) || fclose(f);
}
