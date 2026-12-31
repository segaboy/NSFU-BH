/* SPDX-License-Identifier: Apache-2.0
 * Runs src/looks.h on the PC for tests/test_looks.py. The first argument is
 * the table of the disc, and the second one receives the table of light after
 * every row "paint tint spoiler pipes rows" of the input. Fewer than no rows
 * are slopes that it prepares. */
#include <stdio.h>
#include "optics.h"
static unsigned char table[4096]; /* More than there is, so that another layout shows. */
#define LOOKS ((const LookTable *)table)
#include "looks.h"

int main(int argc,char **argv) {
    FILE *f=argc==3?fopen(argv[1],"rb"):0;
    size_t size=f?fread(table,1,sizeof(table),f):0;
    if(f) fclose(f);
    f=size==sizeof(LookTable)?fopen(argv[2],"wb"):0;
    if(!f) return 1;
    unsigned want[LIGHTS];
    int rows;
    while(scanf("%u %u %u %u %d",want,want+1,want+2,want+3,&rows)==5) {
        const int left=light_left(want);
        if(rows>=0) light_mix(LOOKS,want,rows);
        else {
            /* Prepare so many slopes of the paint. It only shows once all of them are there. */
            while(rows++) light_prepare(LOOKS,want[0]);
            light_take(want[0]);
        }
        printf("%u %d%d",light_changes,left,light_left(want));
        for(int i=0;i<LIGHTS;i++) printf(" %d",light_next[i]);
        printf("\n");
        fwrite(finish_lut,1,sizeof(finish_lut),f);
    }
    fclose(f);
    /* The words of the save page, and a light over its two seconds. */
    unsigned look=look_set(look_set(look_set(look_worn,LOOK_PAINT,200),LOOK_TINT,3),LOOK_NEON,1);
    int beat=0;
    printf("%x %x\n",look,look_check(LOOKS,look));
    for(int i=0;i<40;i++) printf("%06x\n",look_glow(LOOKS->neon,&beat));
    /* The word with the accents. */
    unsigned word=accent_worn;
    for(int part=0;part<ACCENTS;part++) word=accent_set(word,part,accent_count(LOOKS,part)+(part&1));
    printf("%x %x %u\n",word,accent_check(LOOKS,word),accent_get(word,ACCENT_PIPES));
    return 0;
}
