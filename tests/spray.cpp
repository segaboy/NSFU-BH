// SPDX-License-Identifier: Apache-2.0
// Replay the actual guest's GP0 writes against the BootHush PS1 model.
#include "board_ps1_gpu.h"
#include <cstdio>
#include <cstdlib>

#define BASE 0
#define PS1_GPU_BASE 0x08000000
#define NSFU_PACK 1
#define NATIVE_480 1
#include "board.h"
#undef JOB
#undef GP0

using boothush::board::Ps1Gpu;
static Ps1Gpu gpu;
static RaceBus bus;
static struct { int cooldown; } driver;
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "spray test failed at %d\n",__LINE__); std::exit(1); } } while (0)
static struct Port {
    void operator=(unsigned word) { CHECK(gpu.write(0,word)); }
} port;
#define GP0 port
#define JOB (&bus)
#define NSFU_DRIFT
static int inverse[2048];
static int car_hidden, looks_back, flies;
static int car_flies() { return flies; }
#include "spray.h"

int main() {
    std::vector<uint8_t> ram(Ps1Gpu::kVramBytes,0x20), reference;
    for(int i=1;i<2048;i++) inverse[i]=65536/i;
    gpu.reset(ram.data());
    gpu.wide_allowed=true;
    CHECK(gpu.write(4,0x08000027));
    GP0=0xe3000000;
    GP0=0xe4000000|(479<<10)|639;
    spray_open();
    CHECK(!gpu.pending() && gpu.gp0_words==291 && gpu.uploads==3);
    spray_reset();
    CHECK(gpu.gp0_words==291); // The start of a race leaves the mask alone.
    for(unsigned i=0;i<1024*512;i++) {
        unsigned x=i%1024,y=i/1024;
        if(x>=512 && x<528 && y>=480) continue;
        if(x>=256 && x<288 && y==510) continue;
        // The colors of a wall whose picture is missing. They are opaque and almost black.
        if(x>=288 && x<304 && y==510) { CHECK(ram[2*i]==0x42 && ram[2*i+1]==0x08); continue; }
        CHECK(ram[2*i]==0x20 && ram[2*i+1]==0x20);
    }
    const auto clean=ram;
    bus.phase=2; bus.speed=96; bus.horizon=207; bus.camera_x=320; bus.camera_z=96;
    spray_draw();
    CHECK(ram==clean);
    bus.phase=3; bus.drift=256; bus.slip_angle=3584; bus.body_yaw=3968; bus.keys=2;
    spray_draw();
    CHECK(ram==clean);
    bus.phase=2;
    for(int run=0;run<4;run++) {
        spray_reset();
        bus.view=run>>1; // The car and its spray are larger for the close camera.
        const int out=run<2?0:44;
        for(int frame=0;frame<19;frame++) {
            std::copy(clean.begin(),clean.end(),ram.begin());
            bus.frame=frame;
            bus.distance=frame*200;
            bus.drift=frame<10?256:0;
            bus.slip_angle=frame<10?3584:0;
            auto before=gpu.gp0_words;
            spray_draw();
            CHECK(!gpu.pending() && gpu.gp0_words-before<=220);
            int changed=0,track=0;
            for(int p=0;p<1024*512;p++) {
                if(ram[2*p]==clean[2*p] && ram[2*p+1]==clean[2*p+1]) continue;
                int x=p%1024,y=p/1024;
                CHECK(x>=128-out && x<500+out && y>290 && y<480);
                if(y>=450) { CHECK(x<300 || x>335); track++; }
                changed++;
            }
            if(frame==8) {
                CHECK(track>120);
                if(!(run&1)) reference=ram;
                else CHECK(reference==ram);
            }
            if(frame<13) CHECK(changed>120);
            if(frame==18) CHECK(changed==0);
        }
    }
    // From the bumper and in front of the car there is no spray to see, and none
    // in a jump. Old spray does not hang in the air when the camera is behind the
    // car again.
    for(int run=0;run<4;run++) {
        spray_reset();
        bus.view=0;
        int left=0;
        for(int frame=0;frame<12;frame++) {
            std::copy(clean.begin(),clean.end(),ram.begin());
            bus.frame=frame;
            bus.distance=frame*200;
            bus.drift=frame<10?256:0;
            bus.slip_angle=frame<10?3584:0;
            car_hidden=run==1 && frame==9;
            looks_back=run==2 && frame==9;
            flies=run==3 && frame==9;
            const auto before=gpu.gp0_words;
            spray_draw();
            CHECK(!gpu.pending());
            if(car_hidden || looks_back || flies) CHECK(gpu.gp0_words==before);
            left=ram!=clean;
        }
        CHECK(left==!run);
    }
}
