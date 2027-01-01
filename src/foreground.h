/* SPDX-License-Identifier: Apache-2.0
 * Player shadow, headlight beams, tail reflections, wake, rain and sparks. The ARM60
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
#ifdef COURSE_JUMPS
/* In the air the car only has its shadow, far below and paler the higher it is. */
static void near_shadow(const Frame *v,int x,int steer) {
    const unsigned dark=(unsigned)bound(72-(player_flight.air>>4),0,72)*0x010101u;
#ifdef NSFU_HUB
    if(v==frame_of+VIEW_JUMP) {
        /* From the camera at the roadside it lies between both ends of the car. There is none in the gap. */
        const int here=section(driver.distance), n=player_flight.up-1, z=watch.z*2621>>8, eye=v->eye_q10+((watch.up-watch.h)*2621>>8);
        if(n<0 || eye<200 || (here>=course_jumps[n][JUMP_EDGE] && here<course_jumps[n][JUMP_LAND])) return;
        const int zoom=JOB->focal*41>>6, mid=lens_far(z)*zoom>>8, near=eye*(lens_far(z-2200)*zoom>>8)>>20, far=eye*(lens_far(z+2200)*zoom>>8)>>20;
        near_patch(JOB->camera_x+((watch.x*2621>>8)*mid>>20),0,JOB->camera_y+((near+far)>>1),1000*mid>>20,((near-far)>>1)+2,dark,0);
        return;
    }
#endif
    const int y=JOB->camera_y+((v->eye_q10+camera_up())*lens_far(v->lens_q10+JOB->camera_z)>>20);
    if(y<500) near_patch(x+steer,-steer,y,ZOOM(v,81),ZOOM(v,23),dark,0);
}
#endif
static void near_car(void) {
    int center=JOB->camera_x, steer=JOB->body_yaw>>8;
    int rear=center-((steer*7)>>2);
    const Frame *v=FRAME;
#ifdef COURSE_JUMPS
    if(car_flies()) { near_shadow(v,rear,steer); return; }
#endif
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
    const int flame=exhaust_flame();
    if(flame && !looks_back) for(int j=2;j<2+pipes;j++) {
        unsigned blue=flame*0x02060c;
        near_patch(mount_x[j],-steer,mount_y[j]+ZOOM(v,14),ZOOM(v,44),ZOOM(v,26),blue,1);
        near_patch(mount_x[j],-steer*2,floor+ZOOM(v,43),ZOOM(v,18),ZOOM(v,54),blue,2);
    }
}
#ifdef NSFU_HUB
/* A place beside the car in the picture, with the lens of chase.h, and how large things are there. What is closer than a metre
 * is behind the edge of the picture, and the camera at a jump sees nothing of it. */
static int glint_x,glint_y,glint_scale;
static int glint_see(int x,int y,int z) {
    int depth=FRAME->lens_q10+JOB->camera_z+facing(z);
    if(depth<1024 || JOB->view==VIEW_JUMP) return 0;
    glint_scale=lens_far(depth);
    glint_x=JOB->camera_x+(facing(bound(x,-5000,5000))*glint_scale>>20);
    glint_y=JOB->camera_y+((FRAME->eye_q10+camera_up()-y)*glint_scale>>20);
    return 1;
}
/* Light at that place, y rows below it. Its size is in Q10 metres, and what lies outside the picture is left out. */
static void glint_patch(int y,int w,int h,unsigned color,int kind) {
    y=glint_y+(y*glint_scale>>20); w=bound(w*glint_scale>>20,0,180); h=bound(h*glint_scale>>20,0,180);
    if(mag(glint_x-320)<320+w && y-h<480) near_patch(glint_x,0,y,w,h,color,kind);
}
/* The smoke, from the newest cloud to the oldest one, which is the nearest to the lens. visuals.py has the picture of a cloud beside
 * those of the lamps, and spray.h the palette. Four ways to turn it make the clouds of a row differ. */
static void near_smoke(void) {
#define CORNERS(a,b,c,d) {((510u*64+16)<<16)|(a),(0xbau<<16)|(b),c,d}
    static const unsigned corner[4][4]={CORNERS(0x8080,0x80ff,0xff80,0xffff),CORNERS(0x80ff,0x8080,0xffff,0xff80),
                                        CORNERS(0xff80,0xffff,0x8080,0x80ff),CORNERS(0xffff,0xff80,0x80ff,0x8080)};
#undef CORNERS
    const int moves=JOB->phase!=3, left=4*driver.lateral, on=4*driver.distance, back=looks_back, covers=!back && !car_hidden;
    const int middle=JOB->camera_x, top=JOB->camera_y, eye=FRAME->eye_q10+camera_up(), behind=FRAME->lens_q10+JOB->camera_z;
    const int brake=JOB->keys&2 && !back?-4000:1<<30; /* The tail lamps shine into what is so near them. */
    const int dim=back?10:9; /* Whoever looks back sees all of them behind each other. */
    smoke.veils=0;
    if(moves) {
        if(smoke.bang) --smoke.bang;
        smoke_make();
    }
    Cloud *c=cloud+smoke.next;
    for(int i=CLOUDS;i;--i) {
        if(c==cloud) c+=CLOUDS;
        --c;
        if(!c->thick) continue;
        if(moves) smoke_move(c);
        if(JOB->view==VIEW_JUMP) continue; /* Far from the car that left it. */
        const int z=c->z-on, depth=behind+(back?-z:z);
        if(c->thick<SMOKE_THIN || depth<1024) { c->thick=0; continue; }
        const int scale=lens_far(depth), aside=c->x-left;
        const int x=middle+((back?-aside:aside)*scale>>20), y=top+((eye-c->y)*scale>>20);
        int r=(c->size>>1)*(scale>>3)>>16;
        if(r>150) r=150;
        if(r>y-top) r=y-top; /* Nothing above the horizon. There the sky shines through where this chip has drawn nothing yet. */
        if(r<=0 || mag(x-320)>=320+r || y-r>=480) continue;
        /* What comes close to the lens fades. */
        const int thick=depth<2048?c->thick*((depth-1024)>>2)>>8:c->thick;
        const unsigned light=(unsigned)thick>>dim, *const turn=corner[i&3];
        GP0=0x2e000000|RGB(light*0x010101u+(light>>3)+(z>brake && !c->jet?(light>>1)<<16:0));
        GP0=rawxy(x-r,y-r); GP0=turn[0]; GP0=rawxy(x+r,y-r); GP0=turn[1];
        GP0=rawxy(x-r,y+r); GP0=turn[2]; GP0=rawxy(x+r,y+r); GP0=turn[3];
        if(covers && z<SMOKE_BEHIND && x-r>=64 && x+r<576 && y-r>=224) {
            const int look=(thick>>13)-((SMOKE_BEHIND-z)>>11);
            if(look<=0) continue;
            const int n=smoke.veils++;
            veil[n].x=(short)(x-r); veil[n].y=(short)(y-r); veil[n].size=(short)(2*r-1); veil[n].look=(short)(2*(look>3?3:look)-2+(i&1));
        }
    }
}
/* The sparks, each a line from where the last picture had it, and their light on the wall and in the wet below. */
static void near_sparks(void) {
    static const unsigned ember[]={0xe06018,0xff9c30,0xffd468,0xfff6d0,0xfff6d0};
    if(JOB->phase!=3) sparks_move();
    const unsigned light=(unsigned)sparks.light;
    unsigned from=0;
    if(light && glint_see(sparks.x,sparks.y,sparks.z)) {
        from=near_pt(glint_x,glint_y);
        glint_patch(0,1300,900,light*0x0a0502,1);
        if(glint_see(sparks.x,0,sparks.z)) glint_patch(500,600,1000,light*0x080401,2);
    }
    for(int i=0;i<SPARKS;i++) {
        Spark *s=spark+i;
        if(!s->left) continue;
        if(!glint_see(s->x,s->y,s->z) || glint_x<0 || glint_x>639 || glint_y>479) { s->left=0; continue; }
        /* In a pause it stands still, and the pages of the options push the car aside. */
        const unsigned to=near_pt(glint_x,glint_y), last=JOB->phase==3?to:s->seen?s->seen:from?from:to;
        int thick=bound(1+(glint_scale>>15),2,6), level=mag((int16_t)last-glint_x)>mag(((int)last>>16)-glint_y);
        tri(to,near_pt(glint_x+(level?0:thick),glint_y+(level?thick:0)),last,ember[(s->left+3)>>2]);
        if(JOB->phase!=3) s->seen=to;
    }
}
#endif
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
#ifdef NSFU_HUB
    near_smoke();
    near_sparks();
#endif
    GP0=0xe1000000;
}
