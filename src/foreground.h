/* SPDX-License-Identifier: Apache-2.0
 * Player shadow, headlight beams, tail reflections, wake and rain. The ARM60
 * queues them as soon as the ST018 hands over the PS1 GPU. They cover the
 * whole street, so the ST018 keeps its small program for depth ordering.
 */
#pragma once

static inline unsigned near_pt(int x,int y) {
    return rawxy(bound(x,-185,830),bound(y,-12,498));
}
// Both edges are in screen space. The lamp beam moves with the nose while
// a reflection trails the rear axle. The shadow uses a broad crop of the
// falloff mask to avoid isolated points under the tires.
static void near_patch(int x,int drift,int y,int w,int h,unsigned color,int kind) {
    int u=kind==0?34:kind>=2?128:0;
    int v=kind==0?37:0;
    int r=kind==0?93:u+127, bottom=bound(y+h,0,480);
    unsigned page=kind==0||kind==3?0xda:0xba;
    GP0=0x2e000000|RGB(color);
    GP0=rawxy(x-w,y-h);            GP0=(504u<<22)|((unsigned)v<<8)|(unsigned)u;
    GP0=rawxy(x+w,y-h);            GP0=(page<<16)|((unsigned)v<<8)|(unsigned)r;
    GP0=rawxy(x+drift-w,bottom);   GP0=((unsigned)(127-v)<<8)|(unsigned)u;
    GP0=rawxy(x+drift+w,bottom);   GP0=((unsigned)(127-v)<<8)|(unsigned)r;
}
static void near_car(void) {
    int center=JOB->camera_x, horizon=JOB->horizon, steer=JOB->body_yaw>>8;
    int rear=center-((steer*7)>>2);
    int floor=horizon+30-(JOB->camera_z>>5);
    int brightness=0x353337+JOB->beam*0x030306;
    near_patch(rear+steer,-steer,floor+165,81,23,0x464344,0);
    for(int sign=-1;sign<=1;sign+=2) {
        int wheel=rear+sign*48, tilt=(sign*steer)>>2;
        near_patch(wheel,0,floor+168+tilt,27,13,0x2a2728,0);
        near_patch(center+sign*46+steer*4,-steer*3,horizon+70,115,42,brightness,1);
        near_patch(wheel,-steer*2,floor+208+tilt,28,54,
                   0x320306+bound(JOB->lights,0,5)*0x100101,2);
        if(JOB->skid) near_patch(wheel,-steer*2,floor+230+tilt,16,72,0x171717,3);
        for(int i=0;i<JOB->wake;i++) {
            int shift=(JOB->frame*13+i*37)&127;
            int x=320+sign*(210+shift),y=horizon+shift;
            tri(near_pt(x,y),near_pt(x+sign*54,y+24),near_pt(x+sign*54,y+25),0x8195a2);
        }
    }
    // The nitrous flame lights the road below it and shows in the wet.
    if(JOB->flame) for(int j=2;j<2+pipes;j++) {
        unsigned blue=JOB->flame*0x02060c;
        near_patch(mount_x[j],-steer,mount_y[j]+14,44,26,blue,1);
        near_patch(mount_x[j],-steer*2,floor+208,18,54,blue,2);
    }
}
static void foreground_draw(void) {
    GP0=0xe1000200; // Dither these like the rest of the street.
    if(!car_hidden) near_car();
    if(JOB->wind) {
        int dx=JOB->wind-4;
        for(int k=0;k<21;k++) {
            int x=(k*191+JOB->frame*dx)&1023, y=(k*71+JOB->frame*9)&511;
            tri(near_pt(x,y),near_pt(x+dx,y+6),near_pt(x+dx+1,y+6),0x586571);
        }
    }
    GP0=0xe1000000;
}
