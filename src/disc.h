/* SPDX-License-Identifier: Apache-2.0
 * Courses loaded from the board's media drive. scripts/disc.py writes the
 * layout. The ARM60 owns every request, and the drive copies whole sectors
 * straight into the memory that the renderer reads. */
#pragma once
#define DISC_MAGIC 0x3144424eu   /* "NBD1" */
#define COURSE_MAGIC 0x3143424eu /* "NBC1" */
#define DISC_PORT(offset) PORT(NSFU_MEDIA_BASE+(offset))
enum { DISC_ENTRIES=63, DISC_LOADS=16, DISC_ROADS=4096, DISC_RACE_RAM=0 };

typedef struct { unsigned lba,sectors; char name[24]; } DiscEntry;
typedef struct { unsigned magic,count,reserved[6]; DiscEntry entry[DISC_ENTRIES]; } DiscIndex;
typedef struct { unsigned lba,sectors,target,offset; } DiscLoad;
typedef struct {
    unsigned magic,count,split[2],fixture,loads;
    char name[24];
    DiscLoad load[DISC_LOADS];
} CourseInfo;
_Static_assert(sizeof(DiscIndex)==2048 && sizeof(CourseInfo)<=2048,"disc header size");
_Static_assert(sizeof(struct Road)==8,"road layout");

/* Free race RAM between the save page and the stack. */
#define DISC_INDEX_AT 0x1b0000u
#define COURSE_AT 0x1b0800u
#define disc_index ((const DiscIndex *)DISC_INDEX_AT)
#define loaded ((const CourseInfo *)COURSE_AT)
#define course ((const struct Road *)(COURSE_AT+2048))
#define COURSE_COUNT ((int)loaded->count)
#define COURSE_SPLIT1_Q24 ((int)loaded->split[0])
#define COURSE_SPLIT2_Q24 ((int)loaded->split[1])
#define COURSE_NAME (loaded->name)
#define COURSE_FIXTURE ((int)loaded->fixture)

/* A lap length known only at run time needs real division, which this ARM
 * lacks. The compiler calls these two names. */
unsigned __aeabi_uidiv(unsigned n,unsigned d) {
    unsigned q=0, bit=1;
    if(!d) return 0;
    while(d<n && !(d>>31)) { d<<=1; bit<<=1; }
    for(;bit;bit>>=1,d>>=1) if(n>=d) { n-=d; q|=bit; }
    return q;
}
int __aeabi_idiv(int n,int d) {
    unsigned q=__aeabi_uidiv(n<0?0u-(unsigned)n:(unsigned)n,d<0?0u-(unsigned)d:(unsigned)d);
    return (n<0)!=(d<0)?(int)(0u-q):(int)q;
}

/* Zero, the drive's own error code, or 8 if it never answers. */
static int disc_read(unsigned lba,unsigned sectors,unsigned target,unsigned offset) {
    DISC_PORT(0x10)=lba; DISC_PORT(0x14)=sectors;
    DISC_PORT(0x18)=target; DISC_PORT(0x1c)=offset;
    FENCE();
    DISC_PORT(0x20)=1;
    uint32_t start=TIME;
    while(DISC_PORT(0x04)&1) {
        if(TIME-start>30000000) { DISC_PORT(0x20)=3; return 8; }
        IDLE();
    }
    FENCE();
    return (int)DISC_PORT(0x08);
}
static int disc_open(void) {
    int error=disc_read(0,1,DISC_RACE_RAM,DISC_INDEX_AT);
    if(error) return error;
    return disc_index->magic==DISC_MAGIC && disc_index->count &&
           disc_index->count<=DISC_ENTRIES ? 0 : 9;
}
static int course_load(int index) {
    const DiscEntry *entry=disc_index->entry+index;
    if((unsigned)index>=disc_index->count || entry->sectors<2 || entry->sectors>1+DISC_ROADS*8/2048) return 9;
    int error=disc_read(entry->lba,entry->sectors,DISC_RACE_RAM,COURSE_AT);
    if(error) return error;
    if(loaded->magic!=COURSE_MAGIC || loaded->count<32 || loaded->count>DISC_ROADS ||
       loaded->count*8>(entry->sectors-1)*2048 || loaded->loads>DISC_LOADS) return 9;
    for(unsigned i=0;i<loaded->loads;i++) {
        const DiscLoad *part=loaded->load+i;
        error=disc_read(part->lba,part->sectors,part->target,part->offset);
        if(error) return error;
    }
    return 0;
}
