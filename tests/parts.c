/* SPDX-License-Identifier: Apache-2.0
 * Put tunes together from the parts of a car file, for tests/test_parts.py. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static uint32_t memory[256];
#include "car.h"
#include "parts.h"

int main(int count,char **args) {
    static uint32_t disc[8256*PART_SECTOR/4];
    FILE *file=fopen(args[1],"rb");
    if(!file || fread(disc,1,sizeof disc,file)!=sizeof disc) return 1;
    for(int i=2;i<count;i++) {
        unsigned parts=strtoul(args[i],0,10);
        if(parts<4) parts=part_tune(parts);
        else for(int k=0;k<PARTS;k++) {
            if(part_set(parts,k,part_level(parts,k))!=parts) return 2;
            /* The choices of the garage. */
            for(unsigned choice=0;choice<part_choices(k);choice++) {
                unsigned other=part_choose(parts,k,choice);
                if(part_choice(other,k)!=choice || ((other^parts)&~(3u<<2*k|1u<<(PART_UNIQUE+k)))) return 3;
            }
        }
        part_fit(parts,disc+part_engine_sector(parts)*(PART_SECTOR/4),disc+part_chassis_sector(parts)*(PART_SECTOR/4));
        for(int k=0;k<CAR_TUNE_WORDS;k++) printf("%d ",(int)memory[k]);
        printf("\n");
    }
    return 0;
}
