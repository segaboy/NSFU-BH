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
    int at;               /* A sector with all of its pictures in memory, or LOST. */
    uint16_t have[256];   /* Sixteen cells in a row from x=768 on. */
} Pictures;

// Clang would carry along every address that follows from this number. To work them out anew is shorter.
static inline unsigned plain(unsigned x) { __asm__("" : "+r"(x)); return x; }

/* The view back has taken the places of pictures that lie ahead. */
enum { LOST=-2 };
/* A page and a palette without light, for a wall whose picture is missing. spray.h makes the palette. */
#define DARK (((510u*64+18)<<16)|12)

// One cell on its way to the GPU.
static inline void send_cell(const Pictures *store,unsigned cell,unsigned spot) {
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
#ifdef NSFU_BACK
/* The plan has room for all that a car sees ahead of one sector. Behind the car two panels may want the same place. The
 * nearer one gets it, and the other one stays dark. */
static int complete;      /* The number of the sector behind which nothing is missing any more, plus one. */
static void pictures(int id,int count) {
    Pictures *store=(Pictures *)PICTURES_BASE;
    if(!store->plan || complete==id+1) return;
    unsigned taken[8];
    int room=40;
    for(int i=0;i<8;i++) { taken[i]=0; FENCE(); } // Without a call to clear them.
    for(int i=0;i<16;i++) {
        int sector=id-i,panels=i<6?10:i<10?6:3;
        if(sector<0) sector+=count;
        const unsigned *plan=(const unsigned *)(PICTURES_BASE+store->plan)+10*sector;
        Sector *street=STREET+sector;
        for(int k=0;k<panels;k++) {
            unsigned use=plan[k];
            int here=1;
            unsigned cell=use&1023,spot=(use>>10)&255,wide=(use>>18)&7;
            for(int tall=use>>21;tall;--tall,spot+=16-wide)
                for(int x=wide;x;--x,++cell,++spot) {
                    unsigned bit=1u<<(spot&31),mine=!(taken[spot>>5]&bit);
                    taken[spot>>5]|=bit;
                    if(store->have[spot]==cell) continue;
                    if(!mine || room<=0) { here=0; continue; }
                    store->have[spot]=cell; store->at=LOST; --room;
                    send_cell(store,cell,spot);
                }
            street->look[k]=here?street->own[k]:DARK;
        }
    }
    if(room>0) complete=id+1;
}
#else
__attribute__((noinline)) static void pictures(int id,int count) {
    Pictures *store=(Pictures *)PICTURES_BASE;
    if(!store->plan || store->at==id) return;
    // One sector further on, only what has just come into view can be missing. After a look back it can be everything.
    int step=store->at+1==id,most=store->at==LOST?48:8,sent=0;
    for(int i=0;i<18;i++) {
        // Two sectors more than city() has a panel for.
        int panels=i<8?10:i<12?6:3,sector=id+i;
        if(sector>=count) sector-=count;
        const unsigned *plan=(const unsigned *)(PICTURES_BASE+store->plan)+10*sector;
        Sector *street=STREET+sector;
        for(int k=0;k<panels;k++) {
            if(step && i!=(k<3?17:k<6?11:7)) continue;
            unsigned use=plan[k];
            int here=1;
            unsigned cell=use&1023,spot=(use>>10)&255,wide=(use>>18)&7;
            for(int tall=use>>21;tall;--tall,spot+=16-wide)
                for(int x=wide;x;--x,++cell,++spot) {
                    if(store->have[spot]==cell) continue;
                    // What is close cannot wait for the next frame.
                    if(sent>=(i<4?72:most)) { here=0; continue; }
                    store->have[spot]=cell; ++sent;
                    send_cell(store,cell,spot);
                }
            street->look[k]=here?street->own[k]:DARK;
        }
    }
    if(sent<most) store->at=id;
}
#endif
