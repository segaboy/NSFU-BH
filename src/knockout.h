/* SPDX-License-Identifier: Apache-2.0
 * Fixed point, four-starter adaptation of Michael Malura's re-nfsu
 * Race / RaceSimulation elimination rules. See NOTICE.
 * Slots 0..2 are opponents, slot 3 is the local player.
 */
#pragma once
typedef struct {
    int remaining, out[4], age[4], last;
} Knockout;

static inline void ko_reset(Knockout *k) {
    k->remaining=4;
    k->last=-1;
    for (int i=0;i<4;i++) k->age[i]=k->out[i]=0;
}

// A new cut occurs as the next-to-last survivor completes the required
// lap. The trailing driver need not reach the finish line. Count a tied
// player ahead of the field, then use stable opponent slot order.
static inline int ko_rank(Knockout *k, int length, int player_lap, const int distance[4]) {
    int rank=1, last=-1, crossed=0;
    const int lap=5-k->remaining;
    for (int n=0;n<4;n++) {
        int i=(n+3)&3;
        if(k->out[i]) {
            if(k->age[i]<120) k->age[i]++;
            continue;
        }
        if(last<0 || distance[i]<=distance[last]) last=i;
        if(distance[i]>distance[3]) ++rank;
        crossed+=i==3 ? player_lap>=lap : distance[i]>=length*lap;
    }
    if(k->remaining>1 && crossed>=k->remaining-1) {
        k->last=last;
        k->out[last]=k->remaining--;
    }
    return k->out[3]?k->out[3]:rank;
}

static inline int ko_visible(const Knockout *k, int i) {
    return !k->out[i] || (k->age[i]<120 && !(k->age[i]&8));
}
