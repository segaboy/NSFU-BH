/* SPDX-License-Identifier: Apache-2.0
 * How far a race goes, in Q8 metres. A circuit comes back to its start line.
 * A sprint ends at a finish line. Its course goes on behind that line and
 * then holds the street that leads to the start, so it wraps around as well. */
#pragma once
#define LOOP (COURSE_COUNT*2048)
#ifdef COURSE_FINISH
#define LENGTH (COURSE_FINISH*2048)
/* How far a car may back away from the start. The mirror needs 16 sectors. */
#define BACKSTOP ((COURSE_COUNT-COURSE_SEAM-16)*2048)
/* Where the street behind the finish line ends. Nobody sees that far from the line. */
#define RUNOUT ((COURSE_SEAM-1)*2048)
#else
#define LENGTH LOOP
#endif
