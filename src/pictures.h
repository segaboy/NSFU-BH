/* SPDX-License-Identifier: Apache-2.0
 * Pictures of the walls, loaded while the car drives. A store in Dreamcast RAM
 * holds those of a whole course in cells of 32x32 texels, and says for every
 * sector which of them its panels use and where. scripts/city.py writes it.
 *
 * There is a note of what each cell of the texture pages holds. So it does not
 * matter how the car got to its sector. It can turn back or start again. */
#pragma once
typedef struct {
    unsigned plan;        /* The words of the first sector are so many bytes from here. 0: a course without a store. */
    int at;               /* A sector with all of its pictures in memory. */
    uint16_t have[256];   /* Sixteen cells in a row from x=768 on. */
} Pictures;

// Clang would carry along every address that follows from this number. To work them out anew is shorter.
static inline unsigned plain(unsigned x) { __asm__("" : "+r"(x)); return x; }

__attribute__((noinline)) static void pictures(int id,int count) {
    Pictures *store=(Pictures *)PICTURES_BASE;
    if(!store->plan || store->at==id) return;
    // One sector further on, only what has just come into view can be missing.
    int step=store->at+1==id,room=8;
    for(int k=0;k<10;k++) {
        // Two sectors more than city() has this panel for. What is close cannot wait for the next frame.
        int far=k<3?18:k<6?12:8;
        for(int i=step?far-1:0;i<far && (room>0 || i<4);i++) {
            int sector=id+i;
            if(sector>=count) sector-=count;
            unsigned use=((const unsigned *)(PICTURES_BASE+store->plan))[10*sector+k];
            unsigned cell=use&1023,spot=(use>>10)&255,wide=(use>>18)&7;
            for(int tall=use>>21;tall;--tall,spot+=16-wide)
                for(int x=wide;x;--x,++cell,++spot) {
                    if(store->have[spot]==cell) continue;
                    store->have[spot]=cell; --room;
                    GP0=0xa0000000;
                    unsigned to=plain(spot);
                    GP0=768+((to&15)<<4)+((to>>4)<<21);
                    GP0=rawxy(16,32);
                    const unsigned *from=(const unsigned *)store+256*plain(cell);
#ifdef __arm__
                    // Clang loads the words one by one. Four in a block take 6 cycles instead of 8.
                    int n=32;
                    __asm__ volatile("1:\n\t.rept 2\n\tldmia %0!,{r4,r5,r7,r12}\n\tstr r4,[%2]\n\t"
                        "str r5,[%2]\n\tstr r7,[%2]\n\tstr r12,[%2]\n\t.endr\n\tsubs %1,%1,#1\n\tbne 1b"
                        : "+r"(from),"+r"(n) : "r"(&GP0) : "r4","r5","r7","r12","cc","memory");
#else
                    for(int n=256;n;--n) GP0=*from++;
#endif
                }
        }
    }
    if(room>0) store->at=id;
}
