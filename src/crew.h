/* SPDX-License-Identifier: Apache-2.0
 * Second group of v11 jobs. Posted and committed with the primary batch.
 */
#pragma once
static uint8_t crew_data[13];
#ifdef NSFU_AUX19
static uint8_t start_cue;
#endif

static inline void crew_inputs(int countdown_ticks, int reverse, int recover, int place,
                               int checkpoint, int lap, int progress)
{
    crew_data[1] = sensors[1]; /* traffic cornering */
    crew_data[2] = 1 + (place == 1) + ((lap & 1) << 1) + ((checkpoint & 3) << 2);
    crew_data[4] = countdown_ticks <= 0 ? 1 : countdown_ticks <= 54 ? 2 :
                   countdown_ticks <= 108 ? 3 : 4;
#ifdef NSFU_AUX19
    /* The displayed digit follows this batch of four 60 Hz physics ticks.
     * Two batches for each pip, three for GO. A restart retriggers three. */
    int next = countdown_ticks - 4;
    if (countdown_ticks > 0 && next <= 0)
        start_cue = 10;
    else if (countdown_ticks == 162 || (countdown_ticks > 108 && next <= 108)
             || (countdown_ticks > 54 && next <= 54))
        start_cue = 8;
    else if (start_cue == 8 || start_cue == 10 || start_cue == 11)
        ++start_cue;
    else
        start_cue = 0;
#endif
    crew_data[6] = 1 + !!reverse;
    crew_data[7] = 1 + !!recover;
    crew_data[8] = 1 + (checkpoint & 3);
    crew_data[11] = sensors[3];
    crew_data[3] = (progress & 31) + 1;
}

static inline void crew_post(volatile uint8_t *wire, const uint8_t *cmd, unsigned tag)
{
    unsigned speed = cmd[0] ? cmd[0]-1 : 0;
    crew_data[0] = cmd[3];                           /* impulse */
    crew_data[5] = 1 + (speed >> 2);                 /* 24 km/h */
    crew_data[6] = (crew_data[6] & 3) | (cmd[5]==2 ? 4 : 0);
    /* Eight 48 km/h speed bands and 32 mrad bend bands. */
    unsigned bend_band = sensors[1] ? ((unsigned)sensors[1]-1) >> 2 : 0;
    crew_data[9] = 1 + (speed >> 3) + ((bend_band > 6 ? 6 : bend_band) << 3);
    crew_data[12] = 1 + (cmd[5]==2 && speed > 3);
    for (unsigned j = 0; j < 13; ++j) {
        unsigned v = !cmd[0] ? 0 : cmd[0]==63 ? 63 : crew_data[j];
        wire[16+j] = (uint8_t)(tag | v);
    }
}

static inline unsigned crew_collect(Workers *w, volatile uint8_t *wire, unsigned tag)
{
    static const uint8_t limits[] = {15,
#ifdef NSFU_VECTOR
        63,
#else
        7,
#endif
        7, 7, 3, 7, 1, 4, 3, 3, 7, 7, 7};
    uint8_t v[13];
    for (unsigned j = 0; j < 13; ++j) {
        unsigned reply = wire[32+j];
        if ((reply & 192) != tag || (reply & 63) > limits[j]) return 61+j;
        v[j] = reply & 63;
    }
    w->damage = v[0]; w->pace = v[1] & 7; w->lane = v[2]; w->street = v[3];
    w->avoidance = v[1] >> 3;
    w->launch = v[4]; w->wake = v[5]; w->backup = v[6]; w->rescue = v[7];
    w->marker = v[8]; w->danger = v[9]; w->wind = v[10]; w->delta = v[11];
    w->heat = v[12];
    return 0;
}
