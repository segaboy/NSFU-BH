/* SPDX-License-Identifier: Apache-2.0
 * Runs src/looks.h on the PC for tests/test_looks.py. The first argument is
 * the table of the disc, and the second one receives the table of light after
 * every row "style tint rows" of the input. */
#include <stdio.h>
#include "optics.h"
static unsigned char table[4096];
#define LOOKS ((const LookTable *)table)
#include "looks.h"

int main(int argc,char **argv) {
    FILE *f=argc==3?fopen(argv[1],"rb"):0;
    size_t size=f?fread(table,1,sizeof(table),f):0;
    if(f) fclose(f);
    f=size==sizeof(LookTable)?fopen(argv[2],"wb"):0;
    if(!f) return 1;
    unsigned style,tint;
    int rows;
    while(scanf("%u %u %d",&style,&tint,&rows)==3) {
        look_mix(LOOKS,style,tint,rows);
        printf("%u %d\n",look_changes,look_next);
        fwrite(finish_lut,1,sizeof(finish_lut),f);
    }
    fclose(f);
    /* The words of the save page, and a light over its two seconds. */
    unsigned look=look_set(look_set(look_set(look_worn,LOOK_PAINT,200),LOOK_TINT,3),LOOK_NEON,1);
    int beat=0;
    printf("%x %x\n",look,look_check(LOOKS,look));
    for(int i=0;i<40;i++) printf("%06x\n",look_glow(LOOKS->neon,&beat));
    return 0;
}
