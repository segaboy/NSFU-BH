/* SPDX-License-Identifier: Apache-2.0
 * Compact lettering that needs no texture, five rows of three pixels. */
#pragma once
#define ICE 0x6deaff
#define LEMON 0xf4ff70
#define WHITE 0xf4f4ff
#define PINK 0xff668e
#define INK 0x0b1027
static const unsigned short glyphs[]={
    075557,026227,071747,071717,055711,074717,074757,071111,075757,075717,
    025755,065656,074447,065556,074647,074644,074557,055755,072227,011157,
    055655,044447,057755,057775,075557,075744,075573,075665,074717,072222,
    055557,055552,055775,055255,055722,071247,000700,011244,002020,000002
};
static void word(int x,int y,const char *p,int k,unsigned color) {
    for(;*p;p++,x+=k*4) {
        int c=*p;
        int idx=c>='0'&&c<='9'?c-'0':c>='A'&&c<='Z'?c-'A'+10:
            c=='-'?36:c=='/'?37:c==':'?38:c=='.'?39:-1;
        if(idx<0) continue;
        unsigned g=glyphs[idx];
        for(int j=4;j>=0;j--,g>>=3)
            for(int i=0;i<3;i++) if(g&(4>>i)) rect(x+i*k,y+j*k,k,k,color);
    }
}
