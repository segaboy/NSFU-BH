/* SPDX-License-Identifier: Apache-2.0
 * Separate 15 Hz circular histories in donor order, one sample per worker
 * batch. The two strips beside the steering scale show filtered demand
 * (left) and chassis loads (right).
 */
#pragma once

// The ARM60 window on each bank is 256 bytes. The last 16 stay free, since
// hub.h keeps the NES gearbox's shift points in the MMC5's.
enum { HISTORY19_RING=240 };
static unsigned history19_index;
static inline unsigned history19_at(unsigned t) {
    return t<HISTORY19_RING ? t : t-HISTORY19_RING;
}
static void history19_draw(void) {
    static uint8_t level[21];
    if (!JOB->phase) return;
    if (batch && (JOB->phase==1 || JOB->phase==2)) {
        const int values[] = {
            drive_part(&driver,DRIVE_GAS,JOB->keys&1)-1, drive_part(&driver,DRIVE_STOP,JOB->keys&2)-1, JOB->rpm*4, JOB->gear*42,
            mag(JOB->speed), JOB->boost*4, JOB->boosting*255, JOB->wind*4,
            JOB->wake*4, JOB->heat*4,
            mag(driver.steer)>>5, mag(driver.lateral)>>3, mag(driver.side_speed)>>3,
            JOB->skid*32, driver.cooldown*2, JOB->damage*4, JOB->danger*4,
#ifdef NSFU_PACK
            mag(driver.roll)>>3, mag(driver.pitch)>>3, mag(driver.slip_angle)>>4,
            mag(driver.heave)*2
#else
            mag(course[JOB->segment].slope), mag(course[JOB->segment].bend),
            mag(driver.prev_turn)>>1, JOB->shake*16
#endif
        };
        // Counts through the first round, then stays within the second.
        unsigned t=history19_index;
        history19_index=t==2*HISTORY19_RING-1 ? HISTORY19_RING : t+1;
        for(unsigned i=0;i<21;i++) {
            volatile uint8_t *bank=(volatile uint8_t *)(0x19000000u+(i<<12));
            int value=bound(values[i],0,255);
            bank[history19_at(t)]=value;
            // Three taps, including a 400 ms tail. Clamp before race start.
            int short_lag=bank[history19_at(t<2?0:t-2)];
            int long_lag=bank[history19_at(t<6?0:t-6)];
            level[i]=(value*2+short_lag+long_lag+2)>>2;
        }
    }
    for(int i=0;i<21 && !display_off;i++) {
        int x=i<10?188+i*6:394+(i-10)*6;
        int h=1+((level[i]*7+128)>>8);
        cart19_rect(x,424,4,8,0x10182a);
        cart19_rect(x,432-h,4,h,level[i]>=204?0xff8854:i<10?0x66c3d2:0xada0e4);
    }
}
