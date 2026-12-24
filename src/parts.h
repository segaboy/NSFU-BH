/* SPDX-License-Identifier: Apache-2.0
 * A tune made of separate performance parts. The disc holds the engine rows
 * and the chassis rows of a car for every mix of levels. scripts/parts.py
 * writes them. Two bits per part give its level, 0 to 3. */
#pragma once
enum { PART_WEIGHT, PART_SUSPENSION, PART_ENGINE, PART_TURBO, PART_NITROUS, PART_ECU, PART_GEARBOX,
       PART_TYRES, PART_BRAKES, PARTS };
enum { PART_ENGINE_ROW=512, PART_ENGINE_ROWS=1024, PART_CHASSIS_ROW=64, PART_SECTOR=2048 };

static inline unsigned part_level(unsigned parts,int part) { return parts>>2*part&3; }
static inline unsigned part_set(unsigned parts,int part,unsigned level) {
    return (parts&~(3u<<2*part))|level<<2*part;
}
/* All parts at the level of a tune from the garage. */
static inline unsigned part_tune(unsigned level) { return level*0x15555u; }
static inline unsigned part_engine_row(unsigned parts) {
    return part_level(parts,PART_WEIGHT)|part_level(parts,PART_ENGINE)<<2|part_level(parts,PART_TURBO)<<4|
           part_level(parts,PART_ECU)<<6|part_level(parts,PART_GEARBOX)<<8;
}
static inline unsigned part_chassis_row(unsigned parts) {
    return part_level(parts,PART_WEIGHT)|part_level(parts,PART_SUSPENSION)<<2|part_level(parts,PART_TYRES)<<4|
           part_level(parts,PART_BRAKES)<<6;
}
/* The sector that holds a row, counted from the first one of a car's parts. */
static inline unsigned part_engine_sector(unsigned parts) { return part_engine_row(parts)/(PART_SECTOR/PART_ENGINE_ROW); }
static inline unsigned part_chassis_sector(unsigned parts) {
    return PART_ENGINE_ROWS*PART_ENGINE_ROW/PART_SECTOR+part_chassis_row(parts)/(PART_SECTOR/PART_CHASSIS_ROW);
}

#ifdef CAR_TUNE
/* Write the tune from the two sectors that hold its rows. */
static void part_fit(unsigned parts,const volatile uint32_t *engine,const volatile uint32_t *chassis) {
    volatile uint32_t *tune=(volatile uint32_t *)CAR_TUNE;
    volatile uint32_t *grip=(volatile uint32_t *)&NSFU_GRIP_FRONT, *rear=(volatile uint32_t *)&NSFU_DRIVE_REAR;
    volatile uint32_t *nitro=(volatile uint32_t *)drive_nitro_q8;
    unsigned bottle=part_level(parts,PART_NITROUS);
    engine+=part_engine_row(parts)*PART_ENGINE_ROW%PART_SECTOR/4;
    chassis+=part_chassis_row(parts)*PART_CHASSIS_ROW%PART_SECTOR/4;
    for(int i=0;i<CAR_TUNE_WORDS;i++) tune[i]=engine[i];
    unsigned split=*rear; // The gearbox divides the force between the axles.
    for(int i=0;i<CAR_CHASSIS_WORDS;i++) grip[i]=chassis[i];
    *rear=split;
    if(bottle>=2) for(int i=0;i<6;i++) nitro[i]=engine[CAR_TUNE_WORDS+6*(bottle-2)+i];
}
#endif
