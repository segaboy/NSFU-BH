/* SPDX-License-Identifier: Apache-2.0
 * Exercise both production transform loops on the same mock triangle.
 * The host substitutes storage for the device ports. No player data.
 * With NSFU_BACK this is the street program for the look back.
 */
#include <stdlib.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#define CHECK(e) do { if(!(e)) { fprintf(stderr, "line %d: %s\n", __LINE__, #e); exit(1); } } while (0)
#define NSFU_PACK
static unsigned vram[0x500000/4],ports[0x2000/4];
#define PVR2_VRAM_BASE ((uintptr_t)vram)
#define PVR2_BASE ((uintptr_t)ports)
#define PVR2_FIFO_BASE (PVR2_BASE+0x1200)
#define PS1_GPU_BASE PVR2_BASE
static uintptr_t base_address;
#define BASE base_address
#include "board.h"
static union { RaceBus bus; char page[0x1000]; } race; // The street program keeps its notes behind the bus.
#define SATPTR(n) (ports+(n))
#define SATREG(n) ports[(n)/4]
#define part(...) ((void)0)
static unsigned *car_list;
static int spare, batch;
#ifdef NSFU_BACK
enum { BACK=1 };
#else
enum { BACK=0 };
#endif
#define FACING(n) (BACK?-(n):(n))
#define looks_back BACK
static int facing(int n) { return FACING(n); }
#define exhaust_flame() 0
#define car_up() 0
#include "chase.h"

typedef struct { int x,y,w,s; } Projected;
static Ground line[24];
static int front,center,horizon;
#define NSFU_AUX19
static int lights,shadows,source_x[2],source_y[2];
static void fx(int x,int y,int w,int h,unsigned color,int mode,int streak) {
    shadows+=mode==2;
    if(!streak) return;
    CHECK(lights<2 && w>0 && h>0 && mode==1 && color!=0);
    source_x[lights]=x;
    source_y[lights++]=y-h;
}
static Projected point(int x,int z,int h,int w) {
    return (Projected){center+400*x/z,horizon+400*(VIEW->eye-h)/z,w,1024000/z};
}
static const View *view;
static int focal=400, lip=4096, lip_z; // Of a ramp with a gap behind it. Here there is none at first.
#define RAMP_HIDES(z,y) ((z)>lip_z && (y)>lip)
#include "pursuit.h"

static float value(unsigned bits) {
    float f;
    memcpy(&f,&bits,4);
    return f;
}

// The mock triangle of a car that goes straight ahead, some metres farther away from the lens than the player's, and maybe in the air.
static void check_corners(int i,int metres) {
    static const int corner[3][3]={{-200,75,0},{200,75,0},{0,-75,125}}; // Forward, to the left and up, in cm.
    const unsigned *list=vram+(0x402000+((i<4?i:i+4)<<16))/4;
    for(int j=0;j<3;++j) {
        float z=view->lens+100*metres+((JOB->camera_z*100)>>10)+FACING(corner[j][0]);
        CHECK(fabsf(value(list[j*8+1])-(center-400*FACING(corner[j][1])/z))<1.5f);
        CHECK(fabsf(value(list[j*8+2])-(horizon+400*(view->eye-JOB->aloft[i]-corner[j][2])/z))<1.5f);
        CHECK(fabsf(value(list[j*8+3])-100/z)<.001f);
    }
}

#ifdef NSFU_BACK
// The cars behind the player's show their fronts, and the wet road the light of their headlights. The mock front lies
// two metres before the middle of a car.
static void pursuers(void) {
    JOB->camera_x=center=320;
    for(JOB->view=0;JOB->view<VIEWS;++JOB->view) for(int pull=0;pull<800;pull+=400) {
        view=VIEW;
        JOB->camera_y=horizon=207;
        JOB->camera_z=pull;
        for(int metres=5;metres<30;metres+=3) {
            int z=view->lens+100*metres+((pull*100)>>10)-200;
            JOB->visible=lights=0;
            JOB->scene[0].distance=JOB->distance-metres*256;
            JOB->scene[0].yaw=0;
            vehicle3d(0);
            CHECK(JOB->visible==1 && lights==2);
            // Both lamps are in their places, and what is on the left of the car lies on the right.
            CHECK(mag(source_y[0]-(horizon+400*view->eye/z))<2 && source_y[1]==source_y[0]);
            CHECK(source_x[0]<source_x[1] && source_x[0]+source_x[1]==2*center);
            check_corners(0,metres);
        }
        // Nobody sees the cars ahead.
        JOB->visible=0;
        JOB->scene[0].distance=JOB->distance+12*256;
        vehicle3d(0);
        CHECK(!JOB->visible);
    }
}
#endif

// The car takes its light from the picture before when there is little time, but never twice, and only if nothing else has changed.
static void check_light(void) {
    enum { NEW, OLD, TURN=16 };
    Shape *b=(Shape *)((char *)vram+block_offset(BLOCK_BODY));
    // One point with one use, for the camera behind the car and for all others.
    *b=(Shape){.points=65537,.records=65537,.list=sizeof(Shape)+32,.uses={65537}};
    const unsigned *v=(const unsigned *)((char *)b+b->list);
    memset(b+1,0,32);
    block_worn=1;
    car_hidden=0;
    Pose pose={.cs=16384,.x=320*16,.y=207*16,.away=7000,.eye=2000,.zoom=256};
    unsigned turned=0;
    #define PICTURE(hurry,light) do { \
        const unsigned place=v[3], turned_to=(unsigned)pose.phase>>2; \
        blocks_turn(&pose,hurry); \
        if((light)==NEW) turned=turned_to; \
        CHECK(v[6]==finish_lut[2*turned] && v[7]==finish_lut[2*turned+1]); \
        moved=v[3]!=place; \
    } while(0)
    #define GO() (pose.phase+=TURN,pose.away+=100)
    int moved;
    PICTURE(1,NEW); CHECK(moved);
    GO(); PICTURE(1,OLD); CHECK(moved);
    GO(); PICTURE(1,NEW); CHECK(moved);
    GO(); PICTURE(0,NEW); CHECK(moved);
    GO(); PICTURE(1,OLD); CHECK(moved);
    PICTURE(1,NEW); CHECK(!moved);                        // The car stands now.
    GO(); pose.all=SHOW_ROUND; PICTURE(1,NEW); CHECK(moved); // Another side of it.
    GO(); light_changes++; PICTURE(1,NEW); CHECK(moved);
    GO(); block_changes++; PICTURE(1,NEW); CHECK(moved);
    GO(); PICTURE(1,OLD); CHECK(moved);
    GO(); PICTURE(0,NEW); CHECK(moved);
    car_hidden=1; GO(); PICTURE(1,OLD); CHECK(!moved);
    car_hidden=0; PICTURE(1,NEW); CHECK(moved);
    block_worn=0;
}

int main(void) {
    base_address=(uintptr_t)&race-STATE;
    FILE *file=fopen("test.bin","rb");
    CHECK(file);
    CHECK(fread(vram+0x100000/4,1,0x3a0000,file)==0x3a0000);
    fclose(file);
    JOB->count=551;
    JOB->phase=2;
    JOB->focal=400;
    JOB->eye_distance=JOB->distance=551*2048; // The lens goes along with the car.
#ifdef NSFU_BACK
    pursuers();
    return 0;
#endif
    // The camera at the bumper does not see the player's car, and has no part in this comparison.
    for(JOB->view=0;JOB->view<VIEW_BUMPER;++JOB->view) for(int degrees=-24;degrees<=24;degrees+=8) {
        view=VIEW;
        JOB->camera_x=center=320-degrees;
        JOB->camera_y=horizon=207+(degrees>>2);
        JOB->camera_z=(degrees+24)*16;
        JOB->body_yaw=degrees*256;
        pvr_prepare();
        JOB->visible=0;
        for(int i=0;i<6;++i) {
            JOB->scene[i].distance=i&1?0:JOB->distance;
            JOB->scene[i].yaw=JOB->body_yaw;
            lights=0;
            vehicle3d(i);
            CHECK(JOB->submitted[i]==1);
            CHECK(lights==2 && source_x[0]>source_x[1]);
            if(!degrees) {
                // Mock rear bumper is two metres behind the mesh origin.
                int z=VIEW->lens+((JOB->camera_z*100)>>10)-200;
                CHECK(source_y[0]==horizon+400*VIEW->eye/z && source_y[1]==source_y[0]);
                CHECK(source_x[0]+source_x[1]==2*center);
                check_corners(i,0);
            } else {
                // Yaw brings the outside lamp closer to the ground edge.
                CHECK((source_y[0]-source_y[1])*degrees>0);
            }
            const unsigned *list=vram+(0x402000+((i<4?i:i+4)<<16))/4;
            for(int j=0;j<3;++j)
                for(int k=1;k<=3;++k) {
                    float delta=value(list[j*8+k])-value(PVR_LIST[j*8+k]);
                    CHECK(fabsf(delta)<(k==3?.001f:1.5f));
                }
        }
        CHECK(JOB->visible==63);
        pvr_field();
    }
    for(int i=0;i<6;++i) CHECK(JOB->draws[i]==7*VIEW_BUMPER);
    // The nose can still be visible after both rear lights have left the
    // bottom of the view. No wet-road streak should survive this pass.
    JOB->camera_z=JOB->view=0;
    view=VIEW;
    JOB->scene[0].distance=JOB->distance-3*256;
    JOB->scene[0].yaw=0;
    lights=0;
    vehicle3d(0);
    CHECK(lights==0 && (JOB->visible&1));
    // A little farther back it has left the picture, and earlier for the close camera.
    JOB->visible=0;
    JOB->scene[0].distance-=16;
    vehicle3d(0);
    CHECK(!JOB->visible);
    JOB->view=VIEW_CLOSE;
    view=VIEW;
    JOB->scene[0].distance=JOB->distance-2*256;
    vehicle3d(0);
    CHECK(!JOB->visible);
    JOB->scene[0].distance+=128;
    vehicle3d(0);
    CHECK(JOB->visible==1);
    // The lens at the bumper looks at the back of the car ahead. It sees a car beside it until its front has passed.
    JOB->view=VIEW_BUMPER;
    view=VIEW;
    JOB->camera_x=center=320;
    JOB->camera_y=horizon=207;
    for(int metres=5;metres<40;metres+=3) {
        JOB->visible=0;
        JOB->scene[0].distance=JOB->distance+metres*256;
        lights=0;
        vehicle3d(0);
        CHECK(JOB->visible==1 && lights==2);
        check_corners(0,metres);
    }
    // A car in the air keeps its shadow on the road, but its lamps no longer shine there. Behind a ramp with a gap nothing shines.
    for(int flies=0;flies<2;++flies) for(int ramp=0;ramp<2;++ramp) for(int metres=8;metres<40;metres+=3) {
        JOB->visible=lights=shadows=0;
        JOB->aloft[0]=flies*160;
        lip=ramp?0:4096;
        JOB->scene[0].distance=JOB->distance+metres*256;
        vehicle3d(0);
        CHECK(JOB->visible==1 && shadows==!ramp && lights==(flies||ramp?0:2));
        check_corners(0,metres);
    }
    JOB->aloft[0]=0;
    lip=4096;
    for(int away=0;away<2;++away) {
        JOB->visible=0;
        JOB->scene[0].distance=JOB->distance+(((view->field-view->lens)*655)>>8)-away;
        vehicle3d(0);
        CHECK(JOB->visible==!away);
    }
    // The results of the menu end at row 286. After the finish a roof 1.45 m high begins below them, even
    // with the camera pulled back by a metre and the front of the roof half a metre before the middle of the car.
    CHECK(207+400*(view_of[VIEW_BACK].eye-145)/(view_of[VIEW_BACK].lens+150)>286);
    check_light();
    return 0;
}
