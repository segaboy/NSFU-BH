/* SPDX-License-Identifier: Apache-2.0
 * ARM60 tyre spray. The PS1 foreground carries the mist behind the
 * PowerVR cars. Only the lightest droplets catch the red brake lamps.
 */
#pragma once

typedef struct {
    int16_t x,y,tilt,sweep;
    uint8_t density,braking,seed;
} SprayPair;

static SprayPair spray_pairs[8];
static unsigned spray_head;

#ifdef NSFU_DRIFT
// Store tyre contacts in course space. As the RX7 advances, reproject the
// previous contacts under the moving chase camera. Only ~2 m of the strip
// between the axle and the bottom of the screen are visible at this lens.
typedef struct { int distance, lateral, yaw, ink; } Tread;
static Tread tread[8];
static void tread_draw(unsigned head,int haze,int yaw) {
    Tread *current=tread+head;
    current->distance=JOB->distance;
    current->lateral=JOB->lateral;
    current->yaw=yaw;
    current->ink=haze>14 && JOB->speed>=35;
    if(!current->ink) return;
    int last_x=0,last_y=0,last_s=0,last_tilt=0;
    int baseline=VIEW->lens-144+((JOB->camera_z*100)>>10);
    // Reuse the middle of the 8-bit mist texture as a feathered tyre mask.
    for(int age=0;age<8;age++) {
        const Tread *sample=tread+((head-age)&7);
        int gap=current->distance-sample->distance;
        if(!sample->ink || gap<0 || gap>4*256) break;
        int z=bound(baseline-((gap*100)>>8),300,850);
        int s=(inverse[z]*400)>>8;
        int offset=((sample->lateral-current->lateral)*100>>8)-sample->yaw*2;
        int x=JOB->camera_x+((offset*s)>>8);
        int y=JOB->horizon+((VIEW->eye*s)>>8);
        if(age && y>last_y) for(int sign=-1;sign<=1;sign+=2) {
            int x1=last_x+sign*((last_s*69)>>8),x2=x+sign*((s*69)>>8);
            int y1=last_y+((sign*last_tilt)>>2),y2=y+((sign*sample->yaw)>>2);
            int w1=(last_s*9)>>8,w2=(s*9)>>8;
            GP0=0x2e181615;
            GP0=rawxy(x1-w1,y1); GP0=((510u*64+16)<<16)|0xeb03;
            GP0=rawxy(x1+w1,y1); GP0=0x00d8eb1c;
            GP0=rawxy(x2-w2,y2); GP0=0xf303;
            GP0=rawxy(x2+w2,y2); GP0=0xf31c;
        }
        if(y>490) break;
        last_x=x; last_y=y; last_s=s; last_tilt=sample->yaw;
    }
    GP0=0xe1000000;
}
#endif

// Once for each program. It takes some milliseconds, which the frame that
// starts a race does not have.
static void spray_open(void) {
    // The palettes of the walls leave columns 512 to 527 below scanout
    // free. Build a soft, stippled 32x32 mask there.
    GP0=0xa0000000; GP0=rawxy(256,510); GP0=rawxy(32,1);
    for(unsigned i=0;i<32;i+=2) {
        unsigned a=i?0x8000+i*1057:0;
        GP0=a|((0x8000+(i+1)*1057)<<16);
    }
    // Behind it the one of a wall without light. See pictures.h.
    GP0=0xa0000000; GP0=rawxy(288,510); GP0=rawxy(16,1);
    for(int i=0;i<8;i++) GP0=0x08420842;
    GP0=0xa0000000; GP0=rawxy(512,480); GP0=rawxy(16,32);
    unsigned seed=0xc13579ab,packed=0;
    for(int y=-15;y<=16;y++) {
        for(int x=-15;x<=16;x++) {
            seed=1664525u*seed+1013904223u;
            int r=bound(245-x*x-y*y,0,245);
            int fog=(r*r*(350+(int)(seed>>24)))>>20;
            packed=(packed>>8)|((unsigned)bound(fog,0,31)<<24);
            if(!(x&3)) GP0=packed;
        }
    }
}
static void spray_reset(void) {
    spray_head=0;
#ifdef NSFU_DRIFT
    for(int i=0;i<8;i++) tread[i].ink=0;
#endif
    for(int i=0;i<8;++i) spray_pairs[i].density=0;
}

static void spray_patch(int x,int y,int w,int h,int dx,unsigned rgb,unsigned flip) {
    // Expand in the direction of travel and shear the bottom edge.
    // CLUT (256,510), page (512,256), 8-bit indexed, additive blend.
    unsigned u=flip?31:0;
    GP0=0x2e000000|RGB(rgb);
    GP0=rawxy(x-w,y-h);     GP0=((510u*64+16)<<16)|0xe000|u;
    GP0=rawxy(x+w,y-h);     GP0=0x00b8e000|(31-u);
    GP0=rawxy(x+dx-w,y+h);  GP0=0xff00|u;
    GP0=rawxy(x+dx+w,y+h);  GP0=0xff00|(31-u);
}

static void spray_draw(void) {
    if(JOB->phase!=2) return;
    if(car_hidden || looks_back || car_flies()) { spray_reset(); return; }
    // Use ST018's own axle and contact shadow projection in native pixels.
    int steer=JOB->body_yaw>>8;
    int rear=JOB->camera_x-((steer*7)>>2);
    const Frame *v=FRAME;
    int floor=AXLE_ROW(v)+ZOOM(v,3);
    int slip=JOB->slip_angle;
    // Cornering without a slide takes up to 4 degrees and leaves no haze.
    int haze=bound((JOB->drift+(mag(slip)>>4)-80)>>2,0,112);
    int speed=bound(JOB->speed,0,300);
    if(speed<35 || driver.cooldown>=117) haze=0;
    int jet=bound((speed-105)>>2,0,24)+(haze>>1);
    unsigned seed=(unsigned)JOB->frame*0x9e3779b9u;
    unsigned head=spray_head++&7;
#ifdef NSFU_DRIFT
    tread_draw(head,haze,steer);
#endif
    SprayPair *p=spray_pairs+head;
    p->density=0;
#ifndef NSFU_HUB // smoke.h has clouds for it.
    // Each side sheds at 15 Hz and advects for eight frames. Emit on
    // first breakaway even when the first half of the pair has passed.
    if(haze && !spray_pairs[(head+7)&7].density) {
        p->x=rear; p->y=floor; p->tilt=steer;
        p->sweep=bound(-(slip>>10),-3,3);
        p->density=haze; p->braking=!!(JOB->keys&2); p->seed=seed>>24;
    }
    for(unsigned age=0;age<8;age++) {
        const SprayPair *q=spray_pairs+((head-age)&7);
        int light=(q->density*(8-(int)age))>>4;
        if(light<5) continue;
        int t=(int)age;
        unsigned tint=light*0x010101u+(light>>2)*(q->braking?0x020001u:0x000102u);
        for(int side=-1;side<=1;side+=2) {
            unsigned n=(q->seed>>(side>0?4:0))&15;
            int x=q->x+side*ZOOM(v,49+t*7)+q->sweep*t;
            int y=q->y+((side*q->tilt)>>2)-t*(3+(int)(n&3));
            spray_patch(x,y,ZOOM(v,15+4*t),ZOOM(v,9+3*t),side*(5+t),tint,n&4);
        }
    }
#endif
    // Low, elongated water fans beneath the higher, drifting mist.
    if(jet>4) {
        for(int side=-1;side<=1;side+=2) {
            int x=rear+side*ZOOM(v,48), y=floor+((side*steer)>>2);
            int tail=6+(int)((seed>>(side>0?18:22))&7)+(haze>>4);
            unsigned tint=jet*0x010101u+(jet>>1)*0x000001u;
            spray_patch(x,y+5,ZOOM(v,6+(jet>>4)),ZOOM(v,tail),side*tail,tint,seed&1);
        }
    }
    GP0=0xe1000000;
}
