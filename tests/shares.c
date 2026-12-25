/* SPDX-License-Identifier: Apache-2.0
 * Runs src/shares.h on the PC for tests/test_shares.py. The input has six numbers for the two paints. The first argument
 * is a file with some words of shares and then with the texels that belong to them, and the second one receives the
 * painted texels. What takes no paint keeps the marks that are there before. */
#include <stdio.h>
#include "shares.h"
enum { WORDS=4096 };
static uint32_t share[WORDS], texel[2*WORDS], painted[2*WORDS];
static ShareTable table;

int main(int argc,char **argv) {
    FILE *f=argc==3?fopen(argv[1],"rb"):0;
    int found=f && fread(share,4,WORDS,f)==WORDS && fread(texel,4,2*WORDS,f)==2*WORDS;
    uint8_t paint[2][3];
    if(f) fclose(f);
    for(int i=0;i<6;i++) found=found && scanf("%hhu",paint[i/3]+i%3)==1;
    f=found?fopen(argv[2],"wb"):0;
    if(!f) return 1;
    for(int row=0;row<SHARE_ROWS;row++) share_row(&table,row,paint[row>=16]);
    for(int i=0;i<2*WORDS;i++) painted[i]=0x1234abcdu;
    for(int at=0;at<WORDS;at+=32) share_mix(&table,share+at,texel+2*at,painted+2*at,32);
    fwrite(painted,4,2*WORDS,f);
    return fclose(f);
}
