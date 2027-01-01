/* SPDX-License-Identifier: Apache-2.0
 * ST018 transforms all visible field models into separate TA lists.
 * Units match the PS1 road pass (cm), sharing grade and bend samples.
 */
#pragma once
#define FLEET_MEM(offset) ((volatile unsigned *)(PVR2_VRAM_BASE+(offset)))

static void vehicle3d(int index) {
    const volatile RaceCar *car=JOB->scene+index;
#ifdef NSFU_AUX19
    if(car->speed<0) return;
#endif
    int gap=FACING(physical_gap(car->distance,FROM(distance)));
    if(gap>122*256 || JOB->phase>=3) return;
    int base=(int)field_list(index);
    const volatile int *m=(const volatile int *)FLEET_MEM(base);
    // Up to 3.7 m from the lens, where a car beside the player's leaves the
    // picture. A van of the disc is longer. Those cars have a number. The
    // lens at the bumper sees a car until the front of it has passed.
    int serial=m[3], near=view->field;
    if(serial && near>0) near=bound(150-m[4],near,520);
    if(gap < (((near-view->lens)*655)>>8)) return;
    int z=view->lens+((gap*100)>>8)+((JOB->camera_z*100)>>10);
    int k=bound((gap+front)>>11,0,15), f=gap+front-k*2048;
    Ground *g=&line[k];
    int x=g->x+(((g[1].x-g->x)*f)>>11)+((FACING(car->lateral)*100)>>8);
    int h=g->h+(((g[1].h-g->h)*f)>>11);
    if(mag(x)>z+view->beside) return;
    int dir=g->dir+(((g[1].dir-g->dir)*f)>>11);
    int yaw=bound((car->yaw>>8)+((dir*57)>>10),-40,40);
    const volatile int *rot=(const volatile int *)FLEET_MEM(0x470000)+80+2*yaw;
    int cs=FACING(rot[0]),sn=FACING(rot[1]);
    volatile unsigned *packet=FLEET_MEM(base+8192);
    int count=m[0],triangles=m[1];
    unsigned neon=(unsigned)m[2];
    m+=4;
    int floor=view->eye-h-JOB->aloft[index];
    // Attach shadows below the tires and cast red streaks into the road
    // material. Draw those in the PS1 pass before the PVR2 depth pass. Beside
    // the lens at the bumper they would lie far outside the picture.
    if(z>=2*view->clip) {
        Projected p=point(x,z,h,0);
        int w=(p.s>>8)+1;
        if(p.x+3*w<0 || p.x-3*w>=640) return;
        const int hidden=RAMP_HIDES(z,p.y);
        if(!hidden) fx(p.x,p.y,2*w,(w*3)>>2,0x5c5550,2,0);
        // In the air a car only has its shadow there.
        if(!hidden && floor+h+100>=view->eye) {
            if(neon) fx(p.x,p.y,(7*w)>>1,(5*w)>>2,neon,1,0);
            // Aim a short pool of light down each vehicle's next road segment.
            // Reflection length grows as the rear axle approaches the lens.
            if(z<3800 && w>=6)
                fx(p.x+((sn*w)>>10),BACK?p.y+w:p.y-(w>>1),2*w,BACK?w:(w>>1)+1,
                   index<3?0x373945:0x413b2e,1,0);
#ifdef NSFU_AUX19
            // The first position in the fleet mesh is the lower rear bumper.
            // Estimate lamp spacing from its half-width and rotate each side in
            // 3-D as for the TA vertices. Both streaks start at road height, so a
            // car passing the camera cannot leave light floating under its centre.
            // The corner of a car of the disc is as wide as the car.
            // From the front it is the other bumper, and the headlights.
            int tail=FACING(m[0]), offset=(m[1]*(serial?3:5))>>2;
            for(int sign=-1;sign<=1;sign++) {
                // The neon light shows in the wet between them.
                if(!sign && !neon) continue;
                int side=sign*offset;
                Projected lamp=point(x+((sn*tail-cs*side)>>12),z+((cs*tail+sn*side)>>12),h,0);
                if(lamp.y>=480) continue;
                int size=(lamp.s>>8)+1;
                int trail=size+((size*size)>>7);
                fx(lamp.x,lamp.y+trail,sign?(size*3)>>2:2*size,trail,
                   !sign?(neon>>1)&0x7f7f7f:BACK?index<3?0x5c6470:0x645c48:index<3?0x710904:0x510503,1,1);
            }
#else
            int rear_x=p.x-((sn*w)>>11);
            int trail=w+2+((w*w)>>6);
            for(int side=-1;side<=1;side+=2)
                fx(rear_x+side*((w*3)>>2),p.y+trail,w>>1,trail,
                   index<3?0x540605:0x3e0403,1,1);
#endif
        }
    }
    // Scalar conversion tables in shared VRAM. Scatter projected Q3
    // positions to the corners which share them, retaining the UV seams.
    const volatile unsigned *screen=FLEET_MEM(0x460000)+4096;
    const volatile unsigned *lens=FLEET_MEM(0x440000);
    int cx=center*8, cy=horizon*8;
    int *key=NOTES->seen[index];
    yaw+=256*BACK*focal; // For the note. The turn is in cs and sn.
    const int zoom=focal*41>>6, lean=JOB->lean[index];
    if(key[0]!=x || key[1]!=z || key[2]!=floor || key[3]!=yaw || key[4]!=cx || key[5]!=cy || key[6]!=serial) {
        key[0]=x; key[1]=z; key[2]=floor; key[3]=yaw; key[4]=cx; key[5]=cy; key[6]=serial;
        for(int i=0;i<count;i++) {
            int a=m[0],b=m[1],c=m[2],uses=m[3]; m+=4;
            int side=x+((sn*a-cs*b)>>12), depth=z+((cs*a+sn*b)>>12);
            const volatile unsigned *d=lens+2*bound(depth,view->clip,16383);
            int size=(int)d[0]*zoom>>8;
            unsigned u=screen[bound(cx+((side*size)>>16),-4096,12287)];
            unsigned v=screen[bound(cy+(((floor-c-((lean*a)>>10))*size)>>16),-4096,12287)];
            unsigned q=d[1];
            while(uses-->0) {
                volatile unsigned *dst=packet+8*(*m++);
                dst[1]=u; dst[2]=v; dst[3]=q;
            }
        }
    }
    JOB->submitted[index]=triangles;
    JOB->visible|=1<<index;
}
