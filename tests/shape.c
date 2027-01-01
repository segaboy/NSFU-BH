/* SPDX-License-Identifier: Apache-2.0
 * Runs src/shape.h on the PC for tests/test_shapes.py. The arguments are a
 * block of a car and a file for its list, then a pose and a shift. One more is
 * the phase of a picture before, whose light stays. With only the first two,
 * the paint gets its places on the other picture. */
#include <stdio.h>
#include <stdlib.h>
#include "optics.h"
static inline int bound(int x,int a,int b) { return x<a?a:x>b?b:x; }
#include "shape.h"

int main(int argc,char **argv) {
    static union { Shape head; unsigned char raw[1<<21]; } block;
    int values[16]={0};
    int32_t shift[3];
    if(argc==2) { /* The sine of every angle in steps of that many. */
        for(int a=0;a<65536;a+=atoi(argv[1])) printf("%d\n",shape_sine((unsigned)a));
        return 0;
    }
    if(argc!=20 && argc!=19 && argc!=3) return 2;
    for(int i=0;i<16 && argc>=19;i++) values[i]=atoi(argv[3+i]);
    FILE *f=fopen(argv[1],"rb");
    if(!f || !fread(block.raw,1,sizeof(block),f) || block.head.magic!=SHAPE_MAGIC) return 1;
    fclose(f);
    uint32_t *list=(uint32_t *)(block.raw+block.head.list);
    if(argc==3) {
        shape_swap(&block.head,list);
        f=fopen(argv[2],"wb");
        return !f || fwrite(block.raw,1,block.head.texture,f)!=block.head.texture;
    }
    for(int i=0;i<3;i++) shift[i]=values[13+i];
    Pose p={values[0],values[1],values[2],values[3],values[4],values[5],values[6],values[7],values[8],values[9],values[10],values[11],
            values[12]};
    if(argc==20) {
        Pose before=p;
        before.away+=512;
        before.phase=atoi(argv[19]);
        shape_draw(&block.head,list,&before,shift,1);
    }
    shape_draw(&block.head,list,&p,shift,argc<20);
    f=fopen(argv[2],"wb");
    if(!f || fwrite(list,32,block.head.records>>16,f)!=block.head.records>>16) return 1;
    fclose(f);
    for(unsigned i=0;i<block.head.spots;i++) {
        int x, y;
        shape_spot((const int32_t *)(&block.head+1)+3*i,&p,&x,&y);
        printf("%d %d\n",x,y);
    }
    return 0;
}
