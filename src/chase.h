/* SPDX-License-Identifier: Apache-2.0
 * Live ARM60 model transform, lighting and Dreamcast TA list submission.
 * Model coordinates are Q10 metres. Depth is positive away from the lens.
 */
#pragma once
#include "optics.h"
#include "looks.h"

#define PVR(reg) PORT(PVR2_BASE+(reg))
/* One image per car: a 1024 x 1024 atlas, the model, then its list. The menu
 * of front.h loads the next car behind the color buffer and then switches. */
enum { PVR_MESH=0x100000, PVR_SPARE=0x5a0000 };
static unsigned pvr_mesh=PVR_MESH;
#define PVR_MODEL ((const volatile int *)(PVR2_VRAM_BASE+pvr_mesh+0x200000))
#define LIST_ADDR (pvr_mesh+0x240000)
#define PVR_LIST ((volatile unsigned *)(PVR2_VRAM_BASE+LIST_ADDR))

#include "depth.h"
static int mount_x[4],mount_y[4],pipes;
static int car_hidden; /* front.h drives without the car for a while, and the camera at the bumper does not see it. */
#ifdef NSFU_PACK
#include "blocks.h"
#include "room.h"
#define car_skin (block_skin!=0)
#else
#define car_skin 0
#endif
/* What the car on display wants in each part of the table of light. */
static void car_light(unsigned *want) {
    unsigned style=(unsigned)JOB->style;
#ifdef NSFU_PACK
    if(car_skin) style=block_style; /* The paint in the picture with the vinyls. */
#endif
    want[LIGHT_PAINT]=car_skin?style|LIGHT_PICTURE:style;
    want[LIGHT_GLASS]=look_get(look_worn,LOOK_TINT);
    /* A car without blocks has neither of the others. */
    want[LIGHT_SPOILER]=light_mixed[LIGHT_SPOILER];
    want[LIGHT_PIPES]=light_mixed[LIGHT_PIPES];
#ifdef NSFU_PACK
    if(block_worn) {
        const unsigned own=accent_get(accent_worn,ACCENT_SPOILER);
        want[LIGHT_SPOILER]=own?LOOK_BASIC-1+own:style;
        want[LIGHT_PIPES]=accent_get(accent_worn,ACCENT_PIPES);
    }
#endif
}
// Reuse the transformed list when the driver and illumination hold still.
// The TA still receives and renders a full list into its target every frame.
static void pvr_transform(void) {
    static int last_cx,last_cy,last_camera,last_yaw;
    static const unsigned *last_light;
    static unsigned last_mesh,last_look;
    const volatile int *model=PVR_MODEL;
    volatile unsigned *const list=PVR_LIST;
#ifdef NSFU_PACK
    int steer=JOB->body_yaw;
#else
    int steer=JOB->steer;
#endif
    int yaw=bound(steer>>6,-96,96);
    if(car_hidden) yaw=0;
    int cs=yaw_cs[192+yaw*2],sn=yaw_cs[193+yaw*2];
#ifdef NSFU_PACK
    static int last_pitch,last_roll,last_bob,last_eye;
    // Match the level ST018 road and vehicle lens in Q10 metres and Q4
    // screen pixels.
    // The TA takes no empty list. Out of view, every triangle ends up flat.
    int cx=car_hidden?1<<20:JOB->camera_x*16,cy=JOB->camera_y*16;
    int camera=FRAME->lens_q10+JOB->camera_z, eye=FRAME->eye_q10-car_up();
    // Small-angle suspension about the chassis center. Q8 degree to
    // Q14 radian conversion, quantized at 1/8 degree to reject chatter.
    int tilt=(JOB->pitch&~31)*286>>8;
    int roll=(JOB->roll&~31)*286>>8;
    int bob=JOB->heave&~7;
    if(car_hidden) { camera=FRAME->lens_q10; cy=tilt=roll=bob=0; } // The same list again.
#else
    int cx=(320-bound(steer>>8,-17,17))*16;
    int cy=(316+JOB->shake*((JOB->frame&1)?1:-1))*16;
    int camera=7987+(bound(JOB->speed,0,320)&~63)+(JOB->boosting?128:0);
#endif
    int phase=car_hidden?0:((JOB->distance>>8)&31)-16;
    int shine=(32+(yaw>>3)+((16-mag(phase))>>2))&31;
    // The paint first, then the rest. The menu takes a few more frames for that. But when a picture on the
    // paint has come or gone, its color must change with it.
    unsigned want[LIGHTS];
    car_light(want);
    const int at_once=JOB->phase || ((light_mixed[LIGHT_PAINT]^want[LIGHT_PAINT])&LIGHT_PICTURE);
    if(light_left(want) && (at_once || spare)) {
        if(!at_once || !light_take(want[LIGHT_PAINT])) light_mix(LOOKS,want,at_once?16:11);
        spare=0;
    }
#ifdef NSFU_PACK
    if(block_worn) {
        Pose pose={facing(cs),facing(sn),cx,cy,camera,eye-bob,tilt,roll,256,shine*4,SHOW_CHASE,0,0};
        if(looks_back) {
            pose.phase^=64;        // The light stays where it is.
            pose.all=SHOW_ROUND;
        }
#if defined(COURSE_HILLS) && defined(NSFU_HUB)
        if(JOB->view==VIEW_JUMP) {
            /* The camera at the roadside. In Q8 degrees the road turns by 57/4 for each 1/1024. */
            const int angle=(JOB->body_yaw+((watch.dir*57)>>2))*182>>8;
            pose.cs=-shape_sine((unsigned)angle+0x4000); pose.sn=-shape_sine((unsigned)angle);
            pose.away=watch.z*2621>>8;
            pose.eye=FRAME->eye_q10+((watch.up-watch.h-player_high())*2621>>8)-bob;
            pose.aside=watch.x*2621>>8;
            pose.zoom=JOB->focal*41>>6;
            while((pose.away>>pose.far)>10752) ++pose.far;
        }
#endif
        if(JOB->room) room_pose(&pose);
        blocks_turn(&pose,batch && !JOB->room); // The worker batch takes up to 5 ms.
        return;
    }
#endif
    // Behind the blocks of a car lies no mesh any more.
    int vertices=model[0];
    pipes=model[2];
    model+=4;
    const unsigned *light=finish_lut+shine*2;
    if(cx==last_cx && cy==last_cy && camera==last_camera && yaw==last_yaw && light==last_light
       && last_mesh==pvr_mesh && last_look==light_changes
#ifdef NSFU_PACK
       && last_pitch==tilt && last_roll==roll && last_bob==bob && last_eye==eye
#endif
       ) return;
#ifdef NSFU_PACK
    last_pitch=tilt; last_roll=roll; last_bob=bob; last_eye=eye;
#endif
    last_cx=cx; last_cy=cy; last_camera=camera; last_yaw=yaw; last_light=light;
    last_mesh=pvr_mesh; last_look=light_changes;
    // The converter links a position to all its UV seams / hard edges.
    // Share a single transform, scatter to packed 32-byte vertex records.
    for(int i=0;i<vertices;++i) {
        int x=model[0],y=model[1],z=model[2],count=model[3];
        model+=4;
        int side=(sn*x-cs*y)>>14, fwd=camera+((cs*x+sn*y)>>14);
#ifdef NSFU_PACK
        int vertical=eye-z-bob-((tilt*x+roll*y)>>14);
        int depth=fwd;
#else
        int down=2867-z;
        int depth=(fwd*15705+down*4669)>>14;
        int vertical=(down*15705-fwd*4669)>>14;
#endif
        const unsigned *d=lens+2*(bound(depth,3072,13311)-3072);
#ifdef NSFU_PACK
        int scale=d[0];
#else
        int scale=d[0]+(d[0]>>3);
#endif
        int sx=cx+((side*scale)>>16),sy=cy+((vertical*scale)>>16);
        if(i<2+pipes) {
            mount_x[i]=(sx+8)>>4; mount_y[i]=(sy+8)>>4;
            continue;
        }
        unsigned px=pixels[bound(sx,0,10239)],py=pixels[bound(sy,0,7679)],pz=d[1];
        for(int j=0;j<count;++j) {
            unsigned ref=*model++;
            volatile unsigned *v=list+((ref&65535)*8);
            const unsigned *tint=light+((ref>>16)*2);
            v[1]=px; v[2]=py; v[3]=pz;
            v[6]=tint[0]; v[7]=tint[1];
        }
    }
}

static void pvr_prepare(void) {
    pvr_transform();
#ifndef NSFU_PACK
    int triangles=PVR_MODEL[1];
#endif
    FENCE();
    PVR(0x144)=0x80000000;
#ifdef NSFU_PACK
}

static void pvr_field(void) {
    // ST018 has acknowledged this frame and released the six VRAM lists.
    // Each visible vehicle carries its own polygon header. The player's
    // strip group below closes the single shared depth pass.
    int mask=JOB->visible;
    for(int i=0;i<6;i++) {
        if((mask&(1<<i)) && facing(physical_gap(JOB->scene[i].distance,FROM(distance)))<5*256) {
            PVR(0x1000)=0x470800;
            PVR(0x1004)=32+42*96;
            break;
        }
    }
    if((mask&7)==7) ++JOB->four_frames;
    for(int i=0;i<6;i++) {
        if(!(mask&(1<<i))) continue;
        PVR(0x1000)=field_list(i)+FIELD_HEAD;
        PVR(0x1004)=32+96*JOB->submitted[i];
        ++JOB->draws[i];
    }
    if(block_worn) {
        blocks_send(JOB->room || looks_back);
        PVR(0x14)=1;
        return;
    }
    int triangles=PVR_MODEL[1];
#endif
    // Textured Gouraud punch-through. GEQUAL inverse depth, bilinear
    // clamped, untwiddled 1024 x 1024 ARGB1555 at the start of the mesh image.
    PORT(PVR2_FIFO_BASE)=0x8484000e;
    PORT(PVR2_FIFO_BASE+4)=0xc2000000;
    PORT(PVR2_FIFO_BASE+8)=0x2091a0ff;
    PORT(PVR2_FIFO_BASE+12)=0x04000000|(pvr_mesh>>3);
    for(unsigned i=4;i<8;i++) PORT(PVR2_FIFO_BASE+4*i)=0;
    PVR(0x1000)=LIST_ADDR;
    PVR(0x1004)=triangles*96+32;  // includes the end-of-list record
    PVR(0x14)=1;
}

static void draw_car(void) {
    car_list=SATPTR(0);
    int light=bound(JOB->lights,0,5), lamps=!car_hidden, top=224;
#ifdef NSFU_PACK
    if(JOB->room) lamps=0;
#endif
#ifdef NSFU_HUB
    if(looks_back) {
#ifdef COURSE_HILLS
        if(JOB->view==VIEW_JUMP && lamps && block_lamps) {
            // Each shines 0.8 m wide. The car can be above the horizon, so the layer of the VDP1 lies higher.
            const int wide=bound((lens_far(watch.z*2621>>8)*820>>12)*(JOB->focal*41>>6)>>16,4,96);
            top=bound(mount_y[0]-128,0,224);
            for(int j=0;j<2;j++) {
                part(0x66000,48,24,mount_x[j]-(wide>>1),mount_y[j]-(wide>>2)+224-top,0xa8,wide>>1);
                car_list[-6]=(uint16_t)(mount_x[j]-(wide>>1)-64+wide-1);
            }
            lamps=0;
        }
#endif
        // The headlights. Far away in the picture lies the tail with its lamps and pipes.
        for(int j=0;j<2 && lamps && block_lamps;j++) part(0x66000,48,24,mount_x[j]-24,mount_y[j]-12,0xa8,24);
        lamps=0;
    }
#endif
    for(int j=0;j<2 && lamps;j++) {
        int x=mount_x[j],y=mount_y[j];
        part(0x64000+(light>=3)*0x1000,48,24,x-24,y-8-light,0xa8,16+2*light);
        if(JOB->backup) part(0x66000,48,24,x-24,y,0xa8,11);
    }
    const int flame=exhaust_flame();
    if(flame && lamps)
        for(int j=2;j<2+pipes;j++)
            part(0x67000,32,48,mount_x[j]-16,mount_y[j]-4,0xa8,10+flame*3+((JOB->frame*7)&7));
#ifdef NSFU_HUB
    if(!JOB->room) car_list=(volatile uint16_t *)veil_draw((volatile uint32_t *)car_list,(volatile uint32_t *)SATPTR(0x600));
#endif
    *car_list=0x8000;
    FENCE();
    SATREG(0x20)=64; SATREG(0x22)=(uint16_t)top; SATREG(0x24)=1; SATREG(4)=1;
}
