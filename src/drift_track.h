/* SPDX-License-Identifier: Apache-2.0
 * The drift tracks. ARM60 score-only opponents, using the type 6 zones from
 * the owner's route. See Michael Malura's re-nfsu, RaceSimulation and NOTICE.
 */
#pragma once
#include "drift_score.h"
static DriftScore slide;
static int points[3], zone_count;
static void track_reset(void) {
    drift_score_reset(&slide,0);
    zone_count=points[0]=points[1]=points[2]=0;
    personal=0;
#ifdef NSFU_RECORDS
    if(circuit>=0) personal=*record_points(RECORDS,circuit,JOB->laps);
#endif
}

static void track_step(int foul) {
    int done=driver.lap>=JOB->laps;
    drift_score_step(&slide,driver.distance,driver.speed,driver.slip_angle,foul,done);
    // The short board car has limited yaw. Use deterministic Club / Pro
    // scales for the PC zone awards while retaining their original weights.
    while(zone_count<DRIFT_ZONES*JOB->laps) {
        int lap=zone_count/DRIFT_ZONES;
        const int *row=drift_zones[zone_count%DRIFT_ZONES];
        if(driver.distance<lap*LENGTH+row[0]) break;
        int base=row[1+(lap!=0)];
        for(int i=0;i<3;i++) {
            int scale=6+((i+zone_count)%3)+JOB->pro*6;
            points[i]+=(base*scale+128)>>8;
        }
        ++zone_count;
    }
    driver.place=1;
    for(int i=0;i<3;i++) driver.place+=points[i]>slide.score;
    if(done) {
        driver.finish=driver.place==1 && slide.score>0 ? 1:2;
        if(slide.score>personal) {
            personal=slide.score;
            new_record=1;
#ifdef NSFU_RECORDS
            if(circuit>=0) *record_points(RECORDS,circuit,JOB->laps)=personal;
#endif
        }
    }
}
