/* SPDX-License-Identifier: Apache-2.0
 * NSFU-BH guest-side v10+ bus driver. Keep a single instance in the ARM
 * simulation. Never clear the wire sequence on a soft race restart.
 */
#ifndef NSFU_WORKERS_H
#define NSFU_WORKERS_H
#include <stdint.h>

typedef struct {
    unsigned gear, rpm, boost, shake, rival, lights, skid;
    unsigned flame, warning, turn, gate, shift, slip;
    unsigned gate_pulse, urgency, corner_light;
    unsigned closing, avoidance;
#ifdef NSFU_PACK
    unsigned beam, skyline_cut;
#endif
#ifdef NSFU_CREW
    unsigned damage, pace, lane, street, launch, wake, backup;
    unsigned rescue, marker, danger, wind, delta, heat;
#endif
} Workers;

static uint8_t sensors[4];
#ifdef NSFU_DRAG_COURSE
// The clutch is open at the tree. Use actual engine revs even at zero mph.
static unsigned manual_rpm;
#endif
static unsigned manual_gear; // Of a player who shifts, or zero.
static uint8_t recorded; // The sounds of sounds.h play in place of the three voices for the engine, the tyres and hits.
static uint8_t resting;  // A song from the disc plays in place of the tune, or nothing.
#ifdef NSFU_CREW
#include "crew.h"
#endif

/* Unsigned gaps in metres, signed change in heading in mrad per sector. */
static inline void worker_sensors(unsigned traffic_gap_m, int bend, unsigned gate_gap_m,
                                  int opponent_gap_m)
{
    unsigned angle = bend < 0 ? 0u - (unsigned)bend : (unsigned)bend;
    sensors[0] = (uint8_t)(traffic_gap_m >= 122 ? 62 : 1 + (traffic_gap_m >> 1));
    sensors[1] = (uint8_t)(angle >= 488 ? 62 : 1 + (angle >> 3));
    sensors[2] = (uint8_t)(gate_gap_m >= 244 ? 62 : 1 + (gate_gap_m >> 2));
    sensors[3] = (uint8_t)((unsigned)opponent_gap_m >= 61 ? 62 : 1 + opponent_gap_m);
}

#ifdef NSFU_PACK
/* A second lane over the two vector workers. Road slopes are signed cm
 * per sector. Encode a 3-bit sample centered on zero for each endpoint. */
static uint8_t road_grade, road_curve;
static inline unsigned grade_band(int value) {
    int level = 4 + ((value + 6) >> 4);
    return level < 0 ? 0 : level > 7 ? 7 : (unsigned)level;
}
static inline unsigned curve_band(int value) {
    unsigned level = ((value < 0 ? 0u - (unsigned)value : (unsigned)value) + 8) >> 4;
    return level > 7 ? 7 : level;
}
static inline void worker_road(int grade0, int grade1, int bend0, int bend1) {
    road_grade = (uint8_t)(grade_band(grade0) | (grade_band(grade1)<<3));
    road_curve = (uint8_t)(curve_band(bend0) | (curve_band(bend1)<<3));
}
#endif

static unsigned workers_submit(Workers *out, const uint8_t commands[16], unsigned mute)
{
    volatile uint8_t *const box = (volatile uint8_t *)0x06000700u;
    volatile uint32_t *const timer = (volatile uint32_t *)0x05000004u;
    static const uint8_t maximum[] = {6, 62, 30, 7, 3, 5, 7, 62,
#if defined(NSFU_AUX19) && defined(NSFU_CREW)
        12, 12, 7,  /* Tire and impact voices also acknowledge cue rows 8..12. */
#else
        7, 7, 7,
#endif
#ifdef NSFU_VECTOR
        61,
#else
        5,
#endif
#ifdef NSFU_GTE
        63,
#else
        15,
#endif
#ifdef NSFU_TWINS
        62, 63,
#else
        6, 7,
#endif
        7};
    unsigned char values[16];
    uint8_t sequence = (uint8_t)(box[0] + 1u);
    unsigned tag = (sequence & 1u) ? 0x40u : 0x80u;
    unsigned start = *timer;
    box[3] = (uint8_t)tag;
    box[4] = (uint8_t)(mute | recorded);
    box[6] = (uint8_t)(mute | resting);
#if defined(NSFU_AUX19) && defined(NSFU_CREW)
    box[5] = start_cue && !mute ? (uint8_t)(tag | start_cue) : 0;
#endif
    for (unsigned j = 0; j < 7; ++j)
        box[16+j] = (uint8_t)(tag | commands[j]);
    for (unsigned j = 10; j < 16; ++j)
        box[16+j] = (uint8_t)(tag | commands[j]);
#ifdef NSFU_CREW
    crew_post(box + 256, commands, tag);
#endif
#ifdef NSFU_PACK
    /* Geometry tag 11 precedes traffic tags 01 and 10 on each latch. */
    box[0x90] = (uint8_t)(192 | road_grade);
    box[0x91] = (uint8_t)(192 | road_curve);
#endif
    box[0] = sequence;  /* post last */
    while (box[1] != sequence) {
        if (*timer - start >= 10000u)
            return box[2] ? box[2] : 17u;
        __asm__ volatile ("swi 0" ::: "memory");
    }
    for (unsigned j = 0; j < 16; ++j) {
        unsigned v = box[32+j];
        values[j] = (uint8_t)(v & 63);
        if ((v & 192) != tag || values[j] > maximum[j] || (!j && !values[j])
            || (j == 13 && (v & 7) == 7) || (j == 11 && (v & 7) > 5))
            return 21u+j;
    }
#ifdef NSFU_CREW
    unsigned fault = crew_collect(out, box + 256, tag);
    if (fault) return fault;
#endif
#ifdef NSFU_PACK
    unsigned light = box[0x92], cut = box[0x93];
    if ((light & cut & 192) != 192) return 76;
    out->beam = (light >> 3) & 7;
    out->skyline_cut = (cut >> 3) & 7;
#endif
    out->gear = values[0];
    out->rpm = values[1];
    out->boost = values[2];
    out->shake = values[3];
    out->rival = values[4];
    out->lights = values[5];
    out->skid = values[6];
    out->flame = values[10];
    out->warning = values[11] & 7;
    out->closing = values[11] >> 3;
    out->turn = values[12] & 15;
    out->corner_light = values[12] >> 4;
    out->gate = values[13] & 7;
    out->gate_pulse = values[13] >> 3;
    out->shift = values[14] & 7;
    out->urgency = values[14] >> 3;
    out->slip = values[15];
    return 0;
}

/* A fault requires a board reboot. The caller must stop submitting when a
 * request times out since there is no cancellation lane in these latches.
 * Tyres are 0 at rest, 1 when cornering hard and 2 in a slide. */
static inline unsigned workers_tick(Workers *out, unsigned speed_kmh,
    int throttle, int braking, int tyres, int nitrous, int crash,
    int ahead, int reset)
{
    uint8_t cmd[16] = {0};
    if (!reset) {
        /* The clutch follows the preceding committed gear for one step. */
        unsigned gear = manual_gear ? manual_gear : out->gear >= 1 && out->gear <= 6 ? out->gear : 1;
        unsigned speed = speed_kmh > 366 ? 366 : speed_kmh;
#ifdef NSFU_GEARS
        /* drive_spin_q5 in 1/32 RPM per m/s. Round m/s to Q8. */
        unsigned spin = drive_spin_q5[gear <= NSFU_GEARS ? gear - 1 : NSFU_GEARS - 1];
        unsigned rpm = ((((speed * 18204u + 128u) >> 8) * spin) + 4096u) >> 13;
        if (rpm < NSFU_IDLE) rpm = NSFU_IDLE;
#ifndef NSFU_RPM_RATIO
#define NSFU_RPM_RATIO ((60u << 16) / NSFU_REDLINE)
#endif
        unsigned target = ((rpm * NSFU_RPM_RATIO) >> 16) + (throttle ? 2u : 0u);
#else
        static const uint8_t ratios[] = {0, 235, 146, 100, 79, 64, 55};
        unsigned target = ((speed * ratios[gear]) >> 8) + (throttle ? 11u : 6u);
#endif
#ifdef NSFU_DRAG_COURSE
        target=(manual_rpm*NSFU_RPM_RATIO+32768u)>>16;
#endif
        cmd[0] = (uint8_t)(1u + ((speed * 10923u) >> 16)); /* /6, exact to 366 */
        cmd[1] = (uint8_t)(target > 62 ? 62 : target);
        cmd[2] = (uint8_t)(1 + !!nitrous);
        cmd[3] = (uint8_t)(1 + !!crash);
        cmd[4] = (uint8_t)(1 + !!ahead);
        cmd[5] = (uint8_t)(1 + !!braking);
        /* 4-bit wheel speed. A slide sounds like heavy braking. */
        cmd[6] = (uint8_t)((braking || tyres > 1 ? 32 : 0) | (tyres ? 16 : 0)
                    | (speed >= 224 ? 14 : speed >> 4));
        cmd[10] = (uint8_t)(1 + (nitrous && throttle && out->boost > 1));
        cmd[11] = sensors[0];
        cmd[12] = sensors[1];
        cmd[13] = sensors[2];
        cmd[14] = (uint8_t)out->rpm;
        cmd[15] = sensors[3];
    }
    return workers_submit(out, cmd, reset != 0);
}

static inline unsigned workers_mute(Workers *out)
{
    static const uint8_t keep[] = {63,63,63,63,63,63,63,0,0,0,63,63,63,63,63,63};
    return workers_submit(out, keep, 1);
}
#endif
