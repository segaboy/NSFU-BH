/* SPDX-License-Identifier: Apache-2.0
 * At speed the city smears away from the point that the car drives to, and the cars stay sharp. How the blur grows with
 * the speed follows Michael Malura's re-nfsu, engine/fx/speed_blur.cpp. See docs/upstream.md. Changed for NSFU-BH: the
 * PS1 averages its finished street with itself, once to three times, each time twice as far away. It does that before
 * anything else comes to the street, and the cars lie on other chips.
 */
#pragma once

enum { BLUR_FROM=25*256, BLUR_MOST=166, BLUR_TABLES=506 };

/* How strong the blur is, in 1/256. It starts at 25 m/s, would be whole at 125 m/s, and stays below two thirds. */
static int blur_strength(int speed) {
    speed=mag(speed)-BLUR_FROM;
    return speed<=0?0:bound(speed*656>>16,0,BLUR_MOST);
}
/* How far the edge of the picture smears on average, in 1/16 pixels. The PC game smears four by four times over 72 pixels
 * times the strength, and blends that with the sharp picture, one and a half times the strength. */
static int blur_reach(int strength) { return strength*strength*864>>16; }

static int blur_now;
static int blur_rush;  /* A camera that stood still gives the picture back to the one behind the car, and that one has to catch up. */

/* Where a wall is black, the sky shines through, for this chip leaves such a pixel empty. An average needs a color there.
 * These are four tables of 256 colors to add. The first one goes by the upper byte of a pixel, and gives the black ones
 * the color of the sky. The others go by the lower byte, and with their step of blue no other pixel has the upper byte of
 * a black one. Besides they make up for the halves that an average drops. Above the middle of the picture the first of
 * the three is enough: it makes red and green even. On the street the trails drop more with each layer, so there is a
 * table for each number of layers. */
static void blur_open(void) {
    const volatile uint32_t *sky=(const volatile uint32_t *)PVR2_VRAM_BASE;
    unsigned red=0,green=0,blue=0;
    for(int i=0;i<64;i++) {
        unsigned c=sky[(60+(i&3)*40)*512+(i>>2)*32+7];
        red+=c>>11&31; green+=c>>6&31; blue+=c&31;
    }
    const unsigned night=0x8000|(blue>>6)<<10|(green>>6)<<5|red>>6;
    GP0=0xa0000000; GP0=rawxy(0,BLUR_TABLES); GP0=rawxy(256,4);
    for(int i=0;i<128;i++) GP0=i==64?night:0;
    for(unsigned n=1;n<4;n++) for(unsigned i=0;i<256;i+=2) {
        const unsigned odd=i>>5&1, more=0x8000|(1+(odd&n>>1&n))<<10|(n+odd)>>1<<5; /* Blue and green. */
        GP0=(i?more|n>>1:0)|(more|(n+1)>>1)<<16;
    }
}
/* The PS1 wants a mark in each pixel for an average. The ST018 turns it on behind the pictures of the walls that it may
 * send first, because the mark would spoil their colors. A zero there does nothing. */
static void blur_ready(void) {
    /* As in the PC game it rises by a fifth in every picture and falls by a tenth. A pause has none of it. */
    const int still=JOB->view==VIEW_JUMP;
    blur_rush=still?bound(blur_rush+51,0,256):blur_rush>25 && JOB->phase!=3?blur_rush-25:0;
    blur_now=JOB->room || still || option(OPTION_SHARP)?0:blur_reach(bound(blur_strength(driver.speed)+(blur_rush*282>>8),0,BLUR_MOST));
    if(blur_now<8) blur_now=0;
    JOB->mark=blur_now?0xe6000001:0;
}
/* Two texels of eight bits lie in each pixel, so a page is 64 pixels wide and its quads take every other one. */
static void blur_table(unsigned upper,unsigned layers) {
    for(unsigned page=0;page<20;page++) {
        const unsigned column=page<10?page:page-10, lower=page<10?0:1, table=BLUR_TABLES+(upper?0:lower?layers:1);
        const unsigned x=column*64, y=lower*256, bottom=lower?480:255;
        GP0=0x2f000000;
        GP0=x|y<<16;           GP0=table<<22|upper;
        GP0=(x+64)|y<<16;      GP0=(0xa0|lower<<4|column)<<16|(upper+128);
        GP0=x|bottom<<16;      GP0=(bottom-y)<<8|upper;
        GP0=(x+64)|bottom<<16; GP0=(bottom-y)<<8|(upper+128);
    }
}
/* One average. far is the way of a pixel at the edge, 320 pixels from the middle, in 1/16 pixels.
 *
 * The chip draws from the top down and from the left, and a pixel that reads where it has just drawn gets that. On the
 * street this makes the trails longer. Over the sky they would never end. So whatever is above the middle of the picture
 * reads from a line below that is still to be drawn, and the far end of the street stays as it is. Higher up the column in
 * the middle goes along with those beside it, or a bridge over the street would break there. */
static void blur_layer(int far) {
    static const int16_t side[]={0,128,256,384,512,640}, level[]={0,128,254,256,384,480};
    static const uint8_t out[]={2,1,3,0,4};
    const int middle=JOB->camera_x, top=JOB->camera_y, in=middle<256?1:middle<384?2:3; /* The column with the middle in it. */
    int u[6], from[5], to[5]; /* Texels at both sides of a column, and at the top and the bottom of a row. */
    for(int i=0;i<6;i++) u[i]=side[i]-(((side[i]-middle)*far*13+32768)>>16);
    from[0]=1+(far*10>>8); to[0]=from[1]=129; to[1]=255;
    from[2]=0; to[2]=2; /* A page has 256 lines. The last two above its end read from the next one. */
    from[3]=0;
    for(int i=3;i<5;i++) to[i]=level[i+1]-256-(((level[i+1]-top)*far*13+32768)>>16);
    from[4]=to[3];
    for(int row=0;row<5;row++) {
        /* Above, a quad and the half of a quad come before those that they read from. Below it is the other way round. */
        const int lower=row>2;
        for(int i=0;i<5;i++) {
            const int c=lower?out[i]:i<in?i:4+in-i, turn=lower?c<2:c>=in;
            if(c==2 && (row==1 || row==2)) continue;
            const int page=u[c]>>6, a=u[c]-page*64, b=u[c+1]-page*64;
            const int x=side[turn?c+1:c], z=side[turn?c:c+1], first=turn?b:a, last=turn?a:b;
            GP0=0x2f000000;
            GP0=rawxy(x,level[row]);   GP0=(unsigned)(from[row]<<8|first);
            GP0=rawxy(z,level[row]);   GP0=(unsigned)(0x100|(row>1)<<4|page)<<16|(unsigned)(from[row]<<8|last);
            GP0=rawxy(x,level[row+1]); GP0=(unsigned)(to[row]<<8|first);
            GP0=rawxy(z,level[row+1]); GP0=(unsigned)(to[row]<<8|last);
        }
    }
}
static void blur_draw(void) {
    if(!blur_now) return;
    const int layers=blur_now<24?1:blur_now<120?2:3;
    int far=layers==1?blur_now*2:layers==2?blur_now*43>>6:blur_now*37>>7;
    blur_table(0,(unsigned)layers);
    blur_table(1,(unsigned)layers);
    for(int i=0;i<layers;i++,far*=2) blur_layer(far);
    GP0=0xe6000000;
}
