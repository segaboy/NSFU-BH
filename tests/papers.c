/* SPDX-License-Identifier: Apache-2.0
 * The rules of src/papers.h and src/name.h, for tests/test_papers.py. The first argument is the table of the career, the
 * second that of the papers and the third the credits. Every line of the input is one question. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "papers.h"
#include "name.h"

static CareerTable events;
static PaperTable papers;
static uint8_t roll[2048*PAPER_ROLL+1];
static uint32_t labels[STICKER_WORDS];

int main(int count,char **args) {
    FILE *file[3];
    char what[16];
    Career me;
    if(count!=4) return 1;
    for(int i=0;i<3;i++) if(!(file[i]=fopen(args[1+i],"rb"))) return 1;
    if(fread(&events,1,sizeof events,file[0])!=sizeof events || events.magic!=CAREER_MAGIC) return 1;
    if(fread(&papers,1,sizeof papers,file[1])!=sizeof papers || papers.magic!=PAPER_MAGIC || fgetc(file[1])!=EOF) return 1;
    if(!fread(roll,1,sizeof roll-1,file[2])) return 1;
    while(scanf("%15s",what)==1) {
        if(!strcmp(what,"won")) { /* The events that the player has won, then parts, stars and looks. */
            int events_won, event, parts, stars, vinyl, decal, n;
            uint8_t level[STYLE_LOOKS];
            unsigned mix=0;
            memset(&me,0,sizeof me);
            if(scanf("%d",&events_won)!=1) return 2;
            while(events_won--) {
                if(scanf("%d",&event)!=1) return 2;
                me.won[event>>5]|=1u<<(event&31);
            }
            for(int part=0;part<PARTS;part++) {
                if(scanf("%d",&parts)!=1) return 2;
                mix=parts>3?mix|1u<<(PART_UNIQUE+part):part_set(mix,part,(unsigned)parts); /* A unique part is a bit of its own. */
            }
            if(scanf("%d %d %d",&stars,&vinyl,&decal)!=3) return 2;
            for(int i=0;i<STYLE_LOOKS;i++) {
                if(scanf("%d",&n)!=1) return 2;
                level[i]=(uint8_t)n;
            }
            for(int page=0;page<PAPER_PAGES;page++) printf("%d ",paper_place(&papers,&me,page));
            printf("%u %u\n",paper_last(&events,&me),paper_earned(&papers,&me,mix,stars,paper_looks(level,vinyl,decal)));
        } else if(!strcmp(what,"record")) {
            unsigned course, event, value, laps;
            if(scanf("%u %u %u %u",&course,&event,&value,&laps)!=4) return 2;
            printf("%u\n",paper_record(&papers,course,event,value,laps));
        } else if(!strcmp(what,"cover")) { /* Its sector, its light, and the numbers of its camera as shape_aim() takes them. */
            unsigned number;
            if(scanf("%u",&number)!=1) return 2;
            const PaperCover *cover=papers.cover+number;
            printf("%u %u",cover->lba,cover->light);
            for(int i=0;i<12;i++) printf(" %d",(int16_t)(cover->turn[i>>1]>>((i&1)<<4)));
            puts("");
        } else if(!strcmp(what,"decal")) { /* The place of one sticker among all bytes, and what it is. */
            unsigned at, value;
            if(scanf("%u %u",&at,&value)!=2) return 2;
            memset(labels,0,sizeof labels);
            ((uint8_t *)labels)[at]=(uint8_t)value;
            printf("%d\n",paper_decal(labels));
        } else if(!strcmp(what,"roll")) { /* All lines forward, and from there back to the first. */
            const uint8_t *line=roll;
            int lines=0, back=0, high=0;
            for(;*line;line=roll_next(line),lines++) {
                printf("%d%s\n",*line,line+1);
                high+=roll_high[*line];
            }
            while(line!=roll) {
                const uint8_t *before=roll_back(line,roll);
                if(roll_next(before)!=line) return 3;
                line=before;
                ++back;
            }
            printf("%d %d %d\n",lines,back,high);
        } else if(!strcmp(what,"name")) { /* The keys of the page, then what the name is, and behind trim and check. */
            char name[NAME_BYTES];
            int keys, key, did=0;
            name_clear(name);
            if(scanf("%d",&keys)!=1) return 2;
            while(keys--) {
                if(scanf("%d",&key)!=1) return 2;
                did=2*did+name_press(name,key);
            }
            printf("%d[%s]",did,name);
            name_trim(name);
            printf("[%s]",name);
            name_check(name);
            printf("[%s]\n",name);
        } else if(!strcmp(what,"bytes")) { /* A save file with these bytes for a name. */
            char name[NAME_BYTES];
            for(int i=0,n;i<NAME_BYTES;i++) {
                if(scanf("%d",&n)!=1) return 2;
                name[i]=(char)n;
            }
            name_check(name);
            printf("[%s]\n",name);
        } else return 2;
    }
    return 0;
}
