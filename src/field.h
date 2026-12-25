/* SPDX-License-Identifier: Apache-2.0
 * The other cars of a race. The images of a package have three rivals and
 * three cars of the traffic, which every board can draw. The disc of hub.py has
 * many more, each with a page of pictures of its own. The menu chooses six of
 * them and loads them in place of the first ones, before the race starts. */
#pragma once

enum { FIELD_RIVALS=3, FIELD_CARS=6 };
enum { FIELD_LIST=0x20000, FIELD_HEAD=8160 };  /* The list of a car behind its page, and the header for the TA in it. */

/* The offset of a car of the disc in the memory of the PVR2. The tables of pursuit.h lie before the last one. */
static inline unsigned field_place(int i) { return i<FIELD_CARS-1?0x380000u+(unsigned)i*0x25800u:0x480000u; }
/* That of the list of any car. */
static inline unsigned field_list(int i) {
    return JOB->riders?field_place(i)+FIELD_LIST:0x400000u+((unsigned)(i<4?i:i+4)<<16);
}
