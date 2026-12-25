/* SPDX-License-Identifier: Apache-2.0
 * Play the rules of the style points from a list of steps, for tests/test_style.py.
 * Arguments: the table, then what to do.
 *   race KIND LAPS LIMIT LOST   steps on stdin. Prints the sum, the draft and the message of each step, then all items.
 *   draft                       steps on stdin. Prints how much each car shelters the player.
 *   stars                       13 levels in each line on stdin. Prints the stars in Q8.
 *   prizes                      points on stdin. Prints how many prizes they are good for. */
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include <string.h>
#include "style.h"

static StyleTable table;
static Style me;

static int race(int kind,int laps,int limit,int lost) {
    StyleStep now, next;
    style_reset(&me,table.item,kind);
    if(fread(&now,sizeof now,1,stdin)!=1) return 1;
    for(int step=0;;step++) {
        int more=fread(&next,sizeof next,1,stdin)==1, draft=0;
        if(more) style_update(&me,&now);
        else style_finish(&me,&now,laps,limit,lost);
        if(step&1) style_read(&me);
        for(int i=0;i<now.cars;i++) draft+=style_draft(&now,i);
        const StyleNews *n=style_news(&me);
        printf("%d %d %d %d %d\n",me.sum,draft,n?n->item:-1,n?n->points:0,n?n->level:0);
        if(!more) break;
        now=next;
    }
    for(int i=0;i<STYLE_ITEMS;i++) printf("%d ",me.tally[i].total/4096);
    printf("\n");
    return 0;
}

int main(int count,char **args) {
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);
#endif
    FILE *file=count>2?fopen(args[1],"rb"):0;
    if(!file || fread(&table,1,sizeof table,file)!=sizeof table || table.magic!=STYLE_MAGIC) return 1;
    if(!strcmp(args[2],"race") && count==7) return race(atoi(args[3]),atoi(args[4]),atoi(args[5]),atoi(args[6]));
    if(!strcmp(args[2],"draft")) {
        StyleStep step;
        while(fread(&step,sizeof step,1,stdin)==1) {
            for(int i=0;i<step.cars;i++) printf("%d ",style_draft(&step,i));
            printf("\n");
        }
        return 0;
    }
    if(!strcmp(args[2],"stars")) {
        for(;;) {
            uint8_t level[STYLE_LOOKS];
            for(int i=0,n;i<STYLE_LOOKS;i++) {
                if(scanf("%d",&n)!=1) return 0;
                level[i]=(uint8_t)n;
            }
            int stars=style_stars(&table,level);
            printf("%d %d\n",stars,style_award(100,stars));
        }
    }
    if(!strcmp(args[2],"prizes")) {
        unsigned points;
        while(scanf("%u",&points)==1) printf("%d\n",style_prizes(&table,points));
        return 0;
    }
    return 1;
}
