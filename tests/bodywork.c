/* SPDX-License-Identifier: Apache-2.0
 * Dress a car by a list of moves, for tests/test_bodywork.py. */
#include <stdio.h>
#include <string.h>
#include "bodywork.h"

int main(void) {
    static CareerCoat coat;
    static uint16_t first[COAT_KINDS+1];
    static uint8_t level[32*COAT_OWNED][8];
    char move[8];
    while(scanf("%7s",move)==1) {
        int kind, number, step, count;
        if(!strcmp(move,"wear")) {
            if(scanf("%d %d %d",&kind,&number,&step)!=3) return 1;
            coat_wear(&coat,kind,(unsigned)number,coat_place(first,&level[0][3],sizeof level[0],kind,(unsigned)number),step);
        } else if(!strcmp(move,"list") || !strcmp(move,"move")) {
            /* The kinds whose prizes the player has, how many parts there are of each kind, then all their levels. */
            unsigned gained;
            if(scanf("%u",&gained)!=1) return 1;
            for(int i=0;i<COAT_KINDS;i++) {
                if(scanf("%d",&count)!=1) return 1;
                first[i+1]=(uint16_t)(first[i]+count);
            }
            for(int i=0;i<first[COAT_KINDS];i++) {
                if(scanf("%d",&step)!=1) return 1;
                level[i][3]=(uint8_t)step;
            }
            if(*move=='m') coat_move(&coat,gained,first,&level[0][3],sizeof level[0]);
            else coat_strip(&coat);
        } else return 2;
        for(int i=0;i<COAT_KINDS;i++) printf("%u:%d ",coat_get(coat.worn,i),coat_level(&coat,i));
        for(unsigned i=0;i<32*COAT_OWNED;i++) if(coat_owned(&coat,i)) printf("+%u ",i);
        printf("%u %u %u\n",(unsigned)coat.worn[0],(unsigned)coat.worn[1],(unsigned)coat.levels);
    }
    return 0;
}
