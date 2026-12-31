/* SPDX-License-Identifier: Apache-2.0
 * What engine_blend() of src/blend.h makes of the curves in a file, for each word from the standard input. */
#include <stdio.h>
#include <stdlib.h>
#include "../src/blend.h"

int main(int argc,char **argv) {
    static union { unsigned char raw[1024]; EngineCurves curves; } file;
    FILE *in=argc>1?fopen(argv[1],"rb"):0;
    unsigned word;
    if(!in || fread(file.raw,1,sizeof file.raw,in)!=sizeof(EngineCurves)) return 1;
    fclose(in);
    while(scanf("%u",&word)==1)
        for(unsigned loop=0;loop<2*ENGINE_LOOPS;loop++) {
            Blend now=engine_blend(&file.curves,word,loop);
            printf("%u %u%c",now.level,now.pitch,loop+1<2*ENGINE_LOOPS?' ':'\n');
        }
    return 0;
}
