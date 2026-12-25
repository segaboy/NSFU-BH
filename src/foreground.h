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
#ifdef NSFU_HUB
/* The neon light lies along the edges of the car on the road, and shows in the wet behind it. */
static void near_glow(const Frame *v,int rear,int steer,int floor) {
    static const int8_t spot[][4]={{-64,-8,70,26},{64,-8,70,26},{-52,11,80,28},{52,11,80,28},{0,16,90,26}};
    static int beat;
    unsigned light=look_get(look_worn,LOOK_NEON);
    if(!light) return;
    unsigned rgb=look_glow(LOOKS->neon+light-1,&beat);
    for(int i=0;i<5;i++) {
        const int8_t *s=spot[i];
        near_patch(rear+ZOOM(v,s[0])+(s[1]<0?steer:0),0,floor+ZOOM(v,s[1]),ZOOM(v,s[2]),ZOOM(v,s[3]),rgb,1);
    }
    for(int sign=-1;sign<=1;sign++)
        near_patch(rear+sign*ZOOM(v,40),-steer*2,floor+ZOOM(v,46),ZOOM(v,34),ZOOM(v,52),(rgb>>1)&0x7f7f7f,2);
}
#endif
// The light of the headlights on the road, and the water that a nearby car throws up. Behind the car lies that of its tail lamps.
static void near_beam(int sign,int steer) {
    const Frame *v=FRAME;
    near_patch(JOB->camera_x+sign*v->beam[1]+steer*4,-steer*3,JOB->horizon+v->beam[0],v->beam[2],v->beam[3],
               looks_back?0x240305+bound(JOB->lights,0,5)*0x0b0101:0x353337+JOB->beam*0x030306,1);
}
/* From the front the headlights shine toward the lens, and each of them shows in the wet. */
static void near_front(const Frame *v,int x,int tilt,int steer,int floor) {
    near_patch(x,-steer*2,floor+ZOOM(v,43)+tilt,ZOOM(v,30),ZOOM(v,54),0x4c4c50,2);
    near_patch(x-steer,-steer*3,floor+ZOOM(v,62),ZOOM(v,112),ZOOM(v,44),0x24242a+JOB->beam*0x030306,1);
}
static void near_wake(int sign) {
    for(int i=0;i<JOB->wake;i++) {
        int shift=(JOB->frame*13+i*37)&127;
        int x=320+sign*(210+shift),y=JOB->horizon+shift;
        tri(near_pt(x,y),near_pt(x+sign*54,y+24),near_pt(x+sign*54,y+25),0x8195a2);
    }
}
static void near_car(void) {
    int center=JOB->camera_x, steer=JOB->body_yaw>>8;
    int rear=center-((steer*7)>>2);
    const Frame *v=FRAME;
    int floor=AXLE_ROW(v);
    near_patch(rear+steer,-steer,floor,ZOOM(v,81),ZOOM(v,23),0x464344,0);
#ifdef NSFU_HUB
    near_glow(v,rear,steer,floor);
#endif
    for(int sign=-1;sign<=1;sign+=2) {
        int wheel=rear+sign*ZOOM(v,48), tilt=(sign*steer)>>2;
        near_patch(wheel,0,floor+ZOOM(v,3)+tilt,ZOOM(v,27),ZOOM(v,13),0x2a2728,0);
        if(looks_back) { near_front(v,wheel,tilt,steer,floor); continue; }
        near_beam(sign,steer);
        near_patch(wheel,-steer*2,floor+ZOOM(v,43)+tilt,ZOOM(v,28),ZOOM(v,54),
                   0x320306+bound(JOB->lights,0,5)*0x100101,2);
        if(JOB->skid) near_patch(wheel,-steer*2,floor+ZOOM(v,65)+tilt,ZOOM(v,16),ZOOM(v,72),0x171717,3);
        near_wake(sign);
    }
    // The nitrous flame lights the road below it and shows in the wet.
    if(JOB->flame && !looks_back) for(int j=2;j<2+pipes;j++) {
        unsigned blue=JOB->flame*0x02060c;
        near_patch(mount_x[j],-steer,mount_y[j]+ZOOM(v,14),ZOOM(v,44),ZOOM(v,26),blue,1);
        near_patch(mount_x[j],-steer*2,floor+ZOOM(v,43),ZOOM(v,18),ZOOM(v,54),blue,2);
    }
}
static void foreground_draw(void) {
    GP0=0xe1000200; // Dither these like the rest of the street.
    if(!car_hidden) near_car();
    // The headlights turn with the camera at the bumper.
    if(JOB->view==VIEW_BUMPER) for(int sign=-1;sign<=1;sign+=2) {
        near_beam(sign,0);
        if(!looks_back) near_wake(sign);
    }
    if(JOB->wind) {
        int dx=JOB->wind-4;
        for(int k=0;k<21;k++) {
            int x=(k*191+JOB->frame*dx)&1023, y=(k*71+JOB->frame*9)&511;
            tri(near_pt(x,y),near_pt(x+dx,y+6),near_pt(x+dx+1,y+6),0x586571);
        }
    }
    GP0=0xe1000000;
}
