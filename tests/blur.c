/* SPDX-License-Identifier: Apache-2.0
 * When the city blurs, and what the blur makes of a picture. A small PS1 GPU here knows upright rectangles, which is all that the
 * blur draws: from the top down and from the left, one half behind the other, and each pixel reads what the picture has by then. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NSFU_PACK
#define NSFU_HUB
#define NATIVE_480
#define PS1_GPU_BASE 0u
#define BASE 0u
static uint32_t panorama[512*480];
#define PVR2_VRAM_BASE ((uintptr_t)panorama)
#include "board.h"
#undef JOB
#undef GP0

enum { W=640, H=480, LAYER=23, QUADS=40, MS=256, OPTION_SHARP=4 };
static RaceBus bus;
static unsigned stream[4096], settings;
static int sent;
#define JOB (&bus)
#define GP0 stream[sent++]
static struct { int speed; } driver;
static int option(unsigned n) { return !!(settings&n); }
#include "blur.h"

static uint16_t video[512][1024], before[512][1024];
static uint8_t drawn[H][W]; /* What the layer has drawn so far: one, and one more for each pixel that it got there from drawn ones. */
static int far_right, lowest;

/* One half of a rectangle. Both halves go the same way through the page, because all sides are upright. */
static void half(const unsigned *q,int second) {
    const int x=(int16_t)q[1], top=(int)q[1]>>16, z=(int16_t)q[3], bottom=(int)q[5]>>16;
    const int u=q[2]&255, v=q[2]>>8&255, p=q[4]&255, o=q[6]>>8&255;
    const unsigned page=q[4]>>16, clut=q[2]>>16;
    const int eight=page>>7&3, add=page>>5&3, mirrored=x>z;
    assert(eight==0 || eight==1 || eight==2);
    for(int y=top;y<bottom;y++) {
        int edge=z+(x-z)*(y-top)/(bottom-top), a=x<edge?x:edge, b=x<edge?edge:x;
        if(second) { a=z<edge?z:edge; b=z<edge?edge:z; }
        for(int i=a;i<b;i++) {
            /* Both counts go from a corner in equal steps, so the whole part is right also where they fall. */
            const int s=(u*mag(z-x)+(p-u)*mag(i-x))/mag(z-x), t=(v*(bottom-top)+(o-v)*(y-top))/(bottom-top);
            const int row=(page>>4&1)*256+t, column=(page&15)*64+(eight==1?s>>eight==s/2?s/2:0:s);
            unsigned texel=video[row][column];
            assert(s>=0 && s<256 && t>=0 && t<256 && row<H && column<W);
            if(eight==1) {
                assert(row==y && column==i && !mirrored); /* The tables go over the picture itself. */
                texel=video[clut>>6][(clut&63)*16+(s&1?texel>>8:texel&255)];
            } else {
                assert(!drawn[y][i]);
                /* Above the middle no trail goes on, but where the road bends, half of a column can read from the other half. */
                if(y<256) assert(row>y && drawn[row][column]<2 && (y<128 || i<256 || i>=384) && (!drawn[row][column] || bus.camera_x!=320));
                else assert(row<=y && row>=256);
                assert(mag(column-bus.camera_x)<=mag(i-bus.camera_x)+1);
                drawn[y][i]=(uint8_t)(y<256?1+drawn[row][column]:1);
                if(y>lowest) lowest=y;
            }
            if(!texel) continue;
            unsigned color=texel&0x7fff, old=video[y][i];
            if(texel&0x8000) {
                color=0;
                for(int k=0;k<15;k+=5) {
                    int n=(int)((texel>>k&31)+(old>>k&31));
                    color|=(unsigned)(add==1?n>31?31:n:n>>1)<<k;
                }
            }
            video[y][i]=(uint16_t)(color|0x8000);
        }
    }
}
/* All that has come for the chip. Returns how many layers there were. */
static int chip(void) {
    int i=0, quads=0;
    while(i<sent) {
        if(stream[i]>>24==0xe6) { assert(stream[i]==0xe6000000 && i==sent-1); i++; continue; }
        if(stream[i]==0xa0000000) {
            const unsigned at=stream[i+1], size=stream[i+2], w=size&65535, h=size>>16;
            assert((at&65535)+w<=1024 && (at>>16)>=H && (at>>16)+h<=512);
            for(unsigned k=0;k<w*h;k++) video[(at>>16)+k/w][(at&65535)+k%w]=(uint16_t)(stream[i+3+k/2]>>16*(k&1));
            i+=3+(int)(w*h/2);
            continue;
        }
        const unsigned *q=stream+i;
        assert(q[0]==0x2f000000 && q[5]==rawxy((int16_t)q[1],(int)q[5]>>16) && q[7]==rawxy((int16_t)q[3],(int)q[5]>>16));
        assert((q[2]>>8&255)==(q[4]>>8&255) && (q[6]>>8&255)==(q[8]>>8&255) && (q[2]&255)==(q[6]&255) && (q[4]&255)==(q[8]&255));
        if(quads>=QUADS && !((quads-QUADS)%LAYER)) memset(drawn,0,sizeof drawn);
        if(quads>=QUADS) {
            const unsigned right=(int16_t)q[1]>(int16_t)q[3]?1:3; /* How far from the edge on the right the picture comes. */
            if((int16_t)q[right]==W) far_right=W-(int)((q[4]>>16&15)*64+(q[right+1]&255));
        }
        half(q,0); half(q,1);
        i+=9; quads++;
        if(quads>QUADS && !((quads-QUADS)%LAYER))
            for(int y=0;y<H;y++) for(int x=0;x<W;x++) assert(!!drawn[y][x]==(y>=256 || y<128 || x<256 || x>=384));
    }
    assert(i==sent && (!quads || (quads-QUADS)%LAYER==0));
    sent=0;
    return quads?(quads-QUADS)/LAYER:0;
}
static int step(int speed) {
    driver.speed=speed;
    blur_ready();
    assert(bus.mark==(blur_now?0xe6000001u:0));
    sent=0; lowest=0;
    memcpy(before,video,sizeof video);
    blur_draw();
    assert(sent<=QUADS*9+3*LAYER*9+1);
    int layers=chip();
    assert(!layers==!blur_now && (!layers || lowest==H-1));
    return layers;
}

static void rules(void) {
    /* Sharp up to 25 m/s, and backwards like ahead. From there on a hundredth for each m/s, up to 0.65. */
    for(int speed=0;speed<=200*MS;speed+=16) {
        int strength=blur_strength(speed);
        assert(strength==blur_strength(-speed) && strength<=blur_strength(speed+16));
        double exact=(speed/256.-25)/100;
        assert(mag((int)(256*(exact<0?0:exact>.65?.65:exact)+.5)-strength)<=1);
    }
    /* The average way of 16 points that the PC game mixes, with its share in the picture: 36 pixels times the strength times one
     * and a half of it, but never more than the whole. */
    for(int strength=0;strength<=BLUR_MOST;strength++) {
        double t=strength/256.;
        assert(mag((int)(16*36*t*(1.5*t>1?1:1.5*t)+.5)-blur_reach(strength))<=1);
    }
    /* A garage, a room, and whoever does not want it. */
    for(int i=0;i<4;i++) {
        bus.room=i&1; settings=i&2?OPTION_SHARP:OPTION_SHARP/2;
        assert(!step(25*MS) && !step(30*MS) && !!step(60*MS)==!i && !!step(-60*MS)==!i);
    }
    bus.room=0; settings=0;
}

static void fill(unsigned color) { for(int y=0;y<H;y++) for(int x=0;x<W;x++) video[y][x]=(uint16_t)color; }

static void layers(void) {
    /* One to three of them. At each speed and with the middle where the bends of the road take it, all pixels come from inside the
     * picture, and a picture at the edge moves as far as the rule says. */
    int last=1;
    for(int speed=36*MS;speed<=100*MS;speed+=777) for(int i=0;i<4;i++) {
        bus.camera_x=(int[]){320,210,430,321}[i]; bus.camera_y=(int[]){207,216,190,225}[i];
        fill(0x8421);
        int n=step(speed), way=blur_now;
        assert(n>=last && n<=3);
        last=n;
        /* The last layer goes twice as far as the one before it, so all together go twice the last one's way without the first's. */
        double all=far_right*16*(2-1./(1<<(n-1)))/2, edge=way*(W-bus.camera_x)/320.;
        assert(all>edge-.06*edge-10 && all<edge+.06*edge+10);
    }
    assert(last==3);
    bus.camera_x=320; bus.camera_y=207;
}

static int part(unsigned color,int k) { return (int)(color>>5*k&31); }
static void light(void) {
    /* The night sky behind the city: one color, as the average of its places. */
    for(int i=0;i<512*480;i++) panorama[i]=(6u<<11|10u<<5|13u)*0x10001;
    blur_open();
    chip();
    const unsigned night=0x8000|13<<10|5<<5|6;
    for(int speed=40*MS;speed<=90*MS;speed+=25*MS) {
        /* A picture of one color keeps it. What is black gets the sky's, which shines through it otherwise. */
        for(unsigned color=0x8000;color<0x10000;color+=color==0x8000?1:941) {
            fill(color);
            const int n=step(speed);
            assert(n);
            unsigned wanted=color==0x8000?night:color;
            for(int y=0;y<H;y+=color==0x8000?1:7) for(int x=0;x<W;x+=3) if(y!=255 && y!=254) for(int k=0;k<3;k++) {
                int more=part(video[y][x],k)-part(wanted,k);
                assert(more>=0 && more<=(y>=256 && n==3?2:1));
            }
        }
        /* A picture with many colors keeps its light, too, though each average drops a half at every other pixel. */
        long sum[2][3]={{0}};
        srand(1);
        for(int y=0;y<H;y++) for(int x=0;x<W;x++) video[y][x]=(uint16_t)(0x8000|(1+(unsigned)rand()%29)<<10|(1+(unsigned)rand()%29)<<5|(1+(unsigned)rand()%29));
        step(speed);
        for(int y=0;y<H;y++) for(int x=0;x<W;x++) for(int k=0;k<3;k++) sum[y>255][k]+=part(video[y][x],k)-part(before[y][x],k);
        for(int k=0;k<3;k++) {
            double above=sum[0][k]/(256.*W), below=sum[1][k]/((H-256.)*W);
            assert(above>-.1 && above<(k<2?.55:1.05) && below>-.1 && below<.1+(k==2)*.5);
        }
    }
}

static void sky(void) {
    /* A wall in front of the sky, on either side. It smears outwards and a little up, and behind that the sky is as it was. What is at
     * the far end stays sharp. */
    for(int side=0;side<2;side++) for(int speed=36*MS;speed<=100*MS;speed+=16*MS) {
        const int a=side?150:420, b=side?220:490;
        fill(0);
        for(int y=60;y<230;y++) for(int x=a;x<b;x++) video[y][x]=0xa108+(uint16_t)(x%7);
        for(int y=128;y<230;y++) for(int x=300;x<310;x++) video[y][x]=0xffff;
        int n=step(speed), outer=b, inner=a, high=60;
        for(int y=0;y<H;y++) for(int x=0;x<W;x++) if(video[y][x] && !(x>=256 && x<384)) {
            if(x>=outer) outer=x+1;
            if(x<inner) inner=x;
            if(y<high) high=y;
            assert(y<230);
        } else if(x>=256 && x<384 && y>=128) assert(video[y][x]==before[y][x]);
        const int reach=2*blur_now*(side?320-a:b-320)/320/16+2*n+2; /* All layers together, for the whole wall. */
        assert(side?outer==b && inner<a+(blur_now<32) && inner>=a-reach-3:inner==a && outer>b-(blur_now<32) && outer<=b+reach+3);
        assert(high<60 && high>=60-n-2*blur_now*8/256-1);
    }
}

static void jump(void) {
    /* The camera beside a jump stands still, so its picture is sharp. The one behind the car has to catch up afterwards: it begins with
     * as much blur as there can be, and a tenth goes in every picture. A pause has nothing of it. */
    const int usual=blur_reach(blur_strength(60*MS));
    fill(0x8421);
    for(int paused=0;paused<2;paused++) {
        bus.view=VIEW_JUMP; bus.phase=2;
        for(int i=0;i<8;i++) assert(!step(60*MS));
        bus.view=VIEW_FAR; bus.phase=paused?3:2;
        int last=blur_reach(BLUR_MOST), pictures=0;
        for(step(60*MS);blur_now>usual;step(60*MS),pictures++) { assert(blur_now<=last && (pictures || blur_now==last)); last=blur_now; }
        assert(blur_now==usual && (paused?!pictures:pictures==10));
    }
    bus.phase=2;
}

static void bridge(void) {
    /* A bridge over the street stays in one piece, wherever the road bends: each of its lines looks the same from side to side. */
    for(int high=10;high<90;high+=39) for(int speed=36*MS;speed<=100*MS;speed+=16*MS) for(int i=0;i<4;i++) {
        bus.camera_x=(int[]){320,210,430,321}[i]; bus.camera_y=(int[]){207,216,190,225}[i];
        fill(0);
        for(int y=high;y<high+30;y++) for(int x=0;x<W;x++) video[y][x]=(uint16_t)(0xa108+y);
        step(speed);
        int lines=0;
        for(int y=0;y<127;y++) {
            lines+=!!video[y][0];
            for(int x=1;x<W;x++) assert(video[y][x]==video[y][0]);
        }
        assert(lines>30 && lines<60);
    }
    bus.camera_x=320; bus.camera_y=207;
}

int main(void) {
    bus.camera_x=320; bus.camera_y=207;
    light();
    rules();
    jump();
    layers();
    sky();
    bridge();
    return 0;
}
