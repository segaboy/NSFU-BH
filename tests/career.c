/* SPDX-License-Identifier: Apache-2.0
 * Play the career's rules from a list of moves, for tests/test_career.py.
 * Every move prints what the player then sees. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "career.h"

static CareerTable table;
static Career me;
static CareerLooks dress;
static CareerCoat shell;

int main(int count,char **args) {
    FILE *file=fopen(args[1],"rb");
    char move[16];
    int a, b, d;
    if(count!=2 || !file || fread(&table,1,sizeof table,file)!=sizeof table || table.magic!=CAREER_MAGIC) return 1;
    while(scanf("%15s %d %d %d",move,&a,&b,&d)==4) {
        uint8_t list[CAREER_OPEN];
        int answer=0, open=career_open(&table,&me,list), missing;
        if(!strcmp(move,"begin")) {
            career_begin(&table,&me,b);
            answer=career_trade(&table,&me,(unsigned)a);
        } else if(!strcmp(move,"buy")) answer=career_buy(&table,&me,a,b);
        else if(!strcmp(move,"look")) answer=career_look_buy(&table,&me,&dress,a,(unsigned)b,d);
        else if(!strcmp(move,"dress")) {
            answer=career_coat_buy(&table,&me,&shell,a+1,(unsigned)b,(unsigned)(8*a+b),d);
            if(answer==CAREER_FINE && (coat_get(shell.worn,a+1)!=(unsigned)b || (int)(shell.levels>>2*(a+1)&3)!=d)) return 3;
        } else if(!strcmp(move,"trade")) answer=career_trade(&table,&me,(unsigned)a);
        else if(!strcmp(move,"finish")) {
            unsigned purse=career_purse(&table,list,open,(unsigned)a,b);
            career_finish(&table,&me,(unsigned)a,purse,d);
            answer=d?(int)purse:0;
        } else if(!strcmp(move,"run")) {
            /* The order of every stage as a number from 0 to 23, and the stages that the player did not finish. */
            CareerRun run={0};
            const CareerEvent *e=table.event+a;
            career_start(&run,(unsigned)a);
            for(;;b/=24,run.stage++) {
                int left[4]={0,1,2,3}, size=4, order=b%24;
                for(int i=0,step=6;i<4;step/=i<2?3-i:1,i++) {
                    int k=order/step;
                    order%=step;
                    run.place[left[k]]=(uint32_t)i+1;
                    for(size--;k<size;k++) left[k]=left[k+1];
                }
                career_race(e,&run,!(d>>run.stage&1));
                if(run.state!=RUN_NEXT) break;
            }
            answer=(int)(run.state*1000+run.stage*100+run.points[3]);
        } else return 2;
        career_check(&table,&me,CAREER_CARS);
        open=career_open(&table,&me,list);
        career_missing(&table,&me,&missing);
        printf("%d %u %u %u %u %d %u",answer,me.cash,me.earned,me.car-1,me.fitted,missing,me.used);
        for(int i=0;i<open;i++) printf(" %d:%d",list[i],career_lock(&table,&me,list,open,list[i]));
        printf("\n");
    }
    return 0;
}
