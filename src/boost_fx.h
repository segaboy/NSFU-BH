/* SPDX-License-Identifier: Apache-2.0
 * ARM60 nitrous light trails. Reproject nearby lamp heads and their
 * reflections with the ST018 camera. The PS1 stretches the existing
 * additive 8-bit halo behind each light, underneath the PVR2 cars.
 */
#pragma once

static int boost_exposure;

static void boost_fx_reset(void) {
    boost_exposure=0;
}

static inline int boost_px(int cm,int scale) {
    return ((cm*scale)>>10)*41>>10;
}

// Pull the blurred end towards the optical centre. The cropped U range
// puts the brightest part of the 128x128 lamp at the moving tip.
static void boost_trail(int cx,int cy,int x,int y,int reach,int width,unsigned rgb) {
    int vx=x-cx;
    if(mag(vx)<96 || x < -48 || x>687) return;
    int a=x-((vx*reach)>>8), b=y-(((y-cy)*reach)>>8);
    if((x<0 && a<0) || (x>639 && a>639)) return;
    if(y-width<136 || y+width>299 || b-width<136 || b+width>299) return;
    GP0=0x2e000000|RGB(rgb);
    GP0=rawxy(a,b-(width>>1)); GP0=(504u<<22)|4u;
    GP0=rawxy(x,y-width);      GP0=0x00ba0040;
    GP0=rawxy(a,b+(width>>1)); GP0=0x7f04;
    GP0=rawxy(x,y+width);      GP0=0x7f40;
}

static void boost_fx_draw(void) {
    if(JOB->phase!=2) return;
    int target=JOB->boosting ? bound(JOB->speed-22,0,144) : 0;
    boost_exposure+=bound(target-boost_exposure,-14,24);
    if(boost_exposure<8 || looks_back) return; // Those behind the car have no trails.
    int cx=JOB->camera_x, cy=JOB->camera_y;
    int j=JOB->segment, f=JOB->distance&2047;
    int z=VIEW->lens-((f*100)>>8)+((JOB->camera_z*100)>>10);
    int bend=bound(course[j].bend,-220,220), dir=-((bend*f)>>11);
    int x=-((JOB->lateral*100)>>8)-((((2*dir+bend)*400)>>10)*f>>11);
    const int tilt=JOB->tilt;
    int h=-(((course[j].slope-tilt)*f)>>11)-JOB->lift;
    int reach=boost_exposure+20;
    // At most three pairs of sources per side, even on a dense avenue.
    int left=3,right=3;
    for(int i=0;i<7 && (left || right);i++) {
        const struct Road *r=course+j;
        int mask=(j&3)==1 ? 3 : r->scenery&3;
        if(mask && z>=800) {
            int scale=(inverse[(z*41+256)>>9]*400)>>5;
            int s=scale>>8;
            int mid=cx+boost_px(x,scale), edge=boost_px(r->width,scale);
            int ground=cy+boost_px(VIEW->eye-h,scale);
            int level=(boost_exposure*bound(s,0,24))>>5;
            unsigned tint=(j&4)?level*0x010000u+(level*3/4)*256u+(level>>1):
                level*0x000001u+(level*3/4)*256u+((unsigned)(level>>1)<<16);
            for(int side=-1;side<=1;side+=2) {
                int *remaining=side<0?&left:&right;
                if(!*remaining || !(mask&(side<0?1:2))) continue;
                int tip=mid+side*(edge-2*s);
                if(mag(tip-cx)<96 || tip < -48 || tip>687) continue;
                --*remaining;
                boost_trail(cx,cy,tip,ground-7*s,reach,5+(s>>2),tint);
                // The reflected source stays on the asphalt. Give it
                // a broader, fainter footprint as it grazes the lens.
                boost_trail(cx,cy,tip,ground,reach,6+(s>>1),(tint>>1)&0x7f7f7f);
            }
        }
        int next=bound(dir+bound(r->bend,-220,220),-980,980);
        x+=((dir+next)*400)>>10;
        dir=next;
        z+=800;
        h+=r->slope-tilt;
        if(++j==COURSE_COUNT) j=0;
    }
    GP0=0xe1000000;
}
