/* SPDX-License-Identifier: Apache-2.0
 * The rules of src/players.h, for tests/test_players.py. Every line of the input does something with the pages, and every line of
 * the output has all players behind it: who plays, and for each one the place, the wins and style points of the page, and the name. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "profile.h"
#include "players.h"

static PlayerPage pages[PLAYERS_MOST+1];

int main(void) {
    char line[64], what[16];
    volatile Records *me=player_records(pages,PLAYER_NOW);
    volatile Extras *mine=player_extras(pages,PLAYER_NOW);
    record_open(me);
    extras_open(mine);
    while(fgets(line,sizeof line,stdin)) {
        uint8_t list[PLAYERS_MOST];
        char name[NAME_BYTES]="";
        int number=0, count;
        if(sscanf(line,"%15s %d %11s",what,&number,name)<2) return 1;
        if(!strcmp(what,"go")) { /* The place says who. For a free one, the name says it. */
            player_change(pages,number);
            record_open(me);
            extras_open(mine);
            if(*name) for(int i=0;i<NAME_BYTES;i++) mine->name[i]=name[i];
        } else if(!strcmp(what,"drop")) player_drop(pages,number);
        else if(!strcmp(what,"race")) { me->wins+=(unsigned)number; mine->style+=(unsigned)number; me->options=(unsigned)number; }
        else if(!strcmp(what,"spoil")) mine->player=(unsigned)number; /* Of a damaged file. */
        else if(!strcmp(what,"taken")) { printf("%d\n",player_taken(pages,name,number)); continue; }
        else return 1;
        extras_open(mine);
        count=player_list(pages,list);
        printf("%d %d",player_now(pages),player_free(pages));
        for(int i=0;i<count;i++) {
            int page=player_page(pages,list[i]);
            const volatile Extras *e=player_extras(pages,page);
            printf(" %d:%u:%u:%u:%s",list[i],player_records(pages,page)->wins,e->style,player_records(pages,page)->options,(const char *)e->name);
        }
        puts("");
    }
    return 0;
}
