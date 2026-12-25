/* SPDX-License-Identifier: Apache-2.0
 * Barriers on a drag strip: boards across a closed lane, and concrete between
 * two lanes. The ARM60 paints them on the finished street like finish.h, so
 * the shadows and lamps of the foreground still cover them.
 */
#pragma once
/* The road at some way from the lens of the player's car, in the direction of the look. False if nobody can see it. */
static int barrier_row(int far,RoadRow *row) {
    int pos=(looks_back?2048-(JOB->distance&2047):JOB->distance&2047)+far, i=bound(pos>>11,0,AHEAD-2), f=pos-i*2048;
    const RoadRow *a=ahead+i;
    if(f>2048) return 0;
    *row=*a;
    row->x+=((a[1].x-a->x)*f)>>11;
    row->z+=((a[1].z-a->z)*f)>>11;
    row->h+=((a[1].h-a->h)*f)>>11;
    return row->z>=FRAME->wall-26;
}
// Up to here behind the car the lens still sees the road beside it, in 1/256 m. The one at the bumper sees it only from
// farther ahead, so there it is less than zero.
static int barrier_behind(void) { return ((VIEW->lens-FRAME->wall)*656)>>8; }
static unsigned barrier_point(int x,int y) { return rawxy(bound(x,-185,830),bound(y,-12,498)); }

/* Where one looks from here to a place on the strip, and the other way round. */
static int barrier_far(int at) { return facing(at-JOB->distance); }
static int barrier_at(int far) { return JOB->distance+facing(far); }
static void barrier_wall(int lane,int from,int to) {
    int near=barrier_far(looks_back?to:from), end=barrier_far(looks_back?from:to);
    near=bound(near,-barrier_behind(),end);
    end=bound(end,near,(AHEAD-2)*2048);
    int seen=0, top=0;
    RoadCut far={0};
    for(int way=end;;) {
        RoadRow r;
        if(!barrier_row(way,&r)) break;
        int at=barrier_at(way), middle=facing(((drag_center(lane,at)+drag_center(lane+1,at))*50)>>8);
        RoadCut a=road_cut(r.x+middle,r.z,r.h,15);
        int high=road_cut(r.x+middle,r.z,r.h+80,15).y;
        if(seen && far.mid<a.mid+640 && far.mid>a.mid-640 && a.mid>-600 && a.mid<1240 && far.y<=r.crest+4) {
            int level=bound(196-(r.z>>5),58,176), side=a.mid<JOB->camera_x?1:-1;
            quad(barrier_point(far.mid+side*far.edge,top),barrier_point(a.mid+side*a.edge,high),
                 barrier_point(far.mid+side*far.edge,far.y),barrier_point(a.mid+side*a.edge,a.y),
                 (unsigned)(level*3/4)*0x010101u);
            quad(barrier_point(far.mid-far.edge,top),barrier_point(far.mid+far.edge,top),
                 barrier_point(a.mid-a.edge,high),barrier_point(a.mid+a.edge,high),(unsigned)level*0x010101u);
        }
        far=a; top=high; seen=1;
        if(way<=near) break;
        // Closer by one sector at most.
        way=bound(barrier_far(looks_back?(at+2048)&~2047:(at-1)&~2047),near,way);
    }
}
// Boards every 8 m, so turning into a closed lane is visible beyond the first.
static void barrier_boards(int lane,int from,int to) {
    int many=((to-from+6*256)>>11)+1;
    for(int i=0;i<many;i++) {
        RoadRow r;
        int at=to-256-(looks_back?many-1-i:i)*2048, spot=at<from?from:at, far=barrier_far(spot);
        if(far<0 || !barrier_row(far,&r)) continue;
        RoadCut a=road_cut(r.x+((facing(drag_center(lane,spot))*100)>>8),r.z,r.h,160);
        if(a.y>r.crest+4 || a.mid+a.edge<0 || a.mid-a.edge>=640) continue;
        int w=bound(a.edge,5,128), h=bound((w*5)>>4,2,40), y=a.y-2*h;
        h_line(a.mid-(w>>1),y,h>>1,2*h,0xa4b0ae);
        h_line(a.mid+(w>>1),y,h>>1,2*h,0xa4b0ae);
        h_line(a.mid-w,y,2*w,h,0x1c2024);
        for(int k=0;k<4;k++) h_slash(a.mid-w+((k*w)>>1),y,w>>2,h,0xffad19);
        h_line(a.mid-w,y,2*w,1,0xfff2ac);
        if(!(JOB->frame&8)) h_line(a.mid-(h>>1),y-h,h,h,0xff3e0e);
    }
}
static void barrier_draw(void) {
    int walked=0;
    // From which place on the strip to which one the player sees.
    int first=looks_back?barrier_at((AHEAD-1)*2048):JOB->distance, last=looks_back?JOB->distance:barrier_at((AHEAD-1)*2048);
    int beside=barrier_behind(), before=looks_back?0:beside, behind=looks_back?beside:0;
    for(unsigned j=0;j<sizeof(drag_walls)/sizeof(*drag_walls);j++) {
        const short *z=drag_walls[j];
        if(!z[2] || z[0]*256>=last+behind || z[1]*256<=first-before) continue;
        if(!walked++) ahead_update();
        for(int k=0;k<3;k++) if(z[2]>>k&1) barrier_wall(k,z[0]*256,z[1]*256);
    }
    for(unsigned j=0;j<sizeof(drag_closures)/sizeof(*drag_closures);j++) {
        const short *z=drag_closures[j];
        if(!z[2] || z[0]*256>=last || z[1]*256<=first) continue;
        if(!walked++) ahead_update();
        for(int k=0;k<4;k++) if(z[2]>>k&1) barrier_boards(k,z[0]*256,z[1]*256);
    }
}
