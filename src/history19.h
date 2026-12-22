/* SPDX-License-Identifier: Apache-2.0
 * Separate 15 Hz circular histories in donor order, one sample per worker
 * batch. The two strips beside the steering scale show filtered demand
 * (left) and chassis loads (right).
 */
#pragma once

static unsigned history19_index;
static void history19_draw(void) {
    static uint8_t level[21];
    if (batch && (JOB->phase==1 || JOB->phase==2)) {
        const int values[] = {
            (JOB->keys&1)*255, ((JOB->keys>>1)&1)*255, JOB->rpm*4, JOB->gear*42,
            mag(JOB->speed), JOB->boost*4, JOB->boosting*255, JOB->wind*4,
            JOB->wake*4, JOB->heat*4,
            mag(driver.steer)>>5, mag(driver.lateral)>>3, mag(driver.side_speed)>>3,
            JOB->skid*32, driver.cooldown*2, JOB->damage*4, JOB->danger*4,
#ifdef NSFU_PACK
            mag(driver.roll)>>3, mag(driver.pitch)>>3, mag(driver.slip_angle)>>4,
            mag(driver.heave)*2
#else
            mag(course[JOB->segment].slope), mag(course[JOB->segment].bend),
            mag(driver.prev_turn)*128, JOB->shake*16
#endif
        };
        unsigned t=history19_index++;
        for(unsigned i=0;i<21;i++) {
            volatile uint8_t *bank=(volatile uint8_t *)(0x19000000u+(i<<12));
            int value=bound(values[i],0,255);
            bank[t&255]=value;
            // Three taps, including a 400 ms tail. Clamp before race start.
            int short_lag=bank[(t<2?0:t-2)&255];
            int long_lag=bank[(t<6?0:t-6)&255];
            level[i]=(value*2+short_lag+long_lag+2)>>2;
        }
    }
    for(int i=0;i<21;i++) {
        int x=i<10?188+i*6:394+(i-10)*6;
        int h=1+((level[i]*7+128)>>8);
        cart19_rect(x,424,4,8,0x10182a);
        cart19_rect(x,432-h,4,h,level[i]>=204?0xff8854:i<10?0x66c3d2:0xada0e4);
    }
}
