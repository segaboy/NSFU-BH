/* SPDX-License-Identifier: Apache-2.0
 * How large things are so far from the lens, in the units of optics.h. Its table covers 3 to 13 metres. In front of it and behind it
 * a thing looks like one of half the size at half the distance. */
#pragma once
__attribute__((unused)) static int lens_far(int depth) {
    int near=0, far=0;
    while(depth<3072) { depth*=2; ++near; }
    while(depth>13311) { depth>>=1; ++far; }
    return ((int)lens[2*(depth-3072)]<<near)>>far;
}
