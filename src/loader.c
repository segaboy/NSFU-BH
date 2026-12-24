/* SPDX-License-Identifier: Apache-2.0
 * Swaps the course of a running board. The race program mutes the board,
 * publishes its last picture and jumps here. This program never returns. It
 * starts the race program that it has read from the disc. */
#define BASE 0
#include "board.h"
#include "hub.h"
#include "letters.h"

static unsigned load(unsigned index) {
    const HubCourse *next=HUB_DISC->course+index;
    // The street program keeps notes of the walls that it has loaded into the
    // texture pages. Old notes are wrong for new pages, so both load together.
    if(HUB->have[HUB_SURFACE]!=next->part[HUB_SURFACE].lba || HUB->have[HUB_PICTURES]!=next->part[HUB_PICTURES].lba)
        HUB->have[HUB_SURFACE]=HUB->have[HUB_PICTURES]=0;
    for(int i=0;i<HUB_PARTS;i++) {
        const HubLoad *part=next->part+i;
        // A race program changes its own data, so it always loads again.
        if(i && HUB->have[i]==part->lba) continue;
        HUB->have[i]=0;
        unsigned error=hub_read(part);
        if(error) return error;
        HUB->have[i]=part->lba;
    }
    HUB->course=index;
    return 0;
}

__attribute__((section(".boot"),noreturn))
void boot(void) {
    // The ST018 draws one more frame while its city is still in memory. It
    // then waits for a request other than zero, which only a race makes.
    JOB->request=0;
    while(JOB->reply) IDLE();
    ++HUB->boots;
    HUB->frames+=JOB->frame;
    HUB->late+=JOB->late;
    hub_wait(); // A save may still be on its way to the disc.
    unsigned before=HUB->course, error=load(HUB->wanted);
    HUB->error=error;
    if(error) {
        // Return to the menu of the course that the player came from.
        HUB->racing=0;
        error=load(before);
    }
    if(error) {
        rect(0,0,320,240,INK);
        word(50,96,"DISC ERROR",3,PINK);
        PORT(ARM60_FRAME_PUBLISH)=JOB->frame+1;
        for(;;) IDLE();
    }
    for(unsigned at=STATE;at<HUB_STATE_END;at+=4) PORT(at)=0;
    FENCE();
    __asm__ volatile("mov sp,%0\n\tmov pc,%1" :: "r"(HUB_STACK),"r"(0));
    __builtin_unreachable();
}
