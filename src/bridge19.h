/* SPDX-License-Identifier: Apache-2.0
 * ARM60 end of the Genesis / ST018 running-light loop. The return value
 * reflects the previous scene, so a new frame never waits on the bridge.
 */
#pragma once

static void bridge19_draw(void) {
    volatile uint8_t *const bridge=(volatile uint8_t *)0x03400000;
    // The rev band, brake lamps and nitrous raise the underbody light level.
    // Keep the sum <=83 so ST018 can add up to 40 from the wet surface.
    *bridge=(uint8_t)(16+(JOB->rpm>>1)+(JOB->lights<<2)+(JOB->boosting?16:0));
    unsigned level=*bridge;
    unsigned color=((level>>3)<<16)|((level>>1)<<8)|level;
#ifdef NSFU_PACK
    // Use the city's indexed road-reflection texture, additive blend mode.
    // Follow each rear lamp as the car yaws. Stop above the lower instruments.
    // The showroom has a dry floor.
    const Frame *v=FRAME;
    int y=bound(AXLE_ROW(v)+1,364,205+v->axle), w=ZOOM(v,15), low=ZOOM(v,21), h=ZOOM(v,20);
    int middle=(mount_x[0]+mount_x[1])>>1;
    for(int j=0;j<2 && !car_hidden && !JOB->room && !car_flies();j++) {
        int x=bound(mount_x[j]+((mount_x[j]-middle)>>2),320-ZOOM(v,100),320+ZOOM(v,100));
        GP0=0x2e000000|RGB(color);
        GP0=rawxy(x-w,y-h);   GP0=(504u<<22)|128;
        GP0=rawxy(x+w,y-h);   GP0=(0xbau<<16)|255;
        GP0=rawxy(x-low,y+h); GP0=(127<<8)|128;
        GP0=rawxy(x+low,y+h); GP0=(127<<8)|255;
    }
#else
    // The synthetic course has no texture atlas or projected lamp mounts.
    int middle=160-bound(JOB->steer>>8,-17,17);
    GP0=0xe1000020;
    for(int sign=-1;sign<=1;sign+=2)
        glow(middle+sign*26-4,202,8,7,color);
#endif
    GP0=0xe1000000;
}
