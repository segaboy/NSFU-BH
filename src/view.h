/* SPDX-License-Identifier: Apache-2.0
 * The chase cameras. All of them look straight ahead. The close one is lower
 * by the same ratio, so the wheels of the player's car stay near their row of
 * the picture. After the finish the menu falls back to the third one, because
 * the cars lie above every letter: from there even a tall roof stays below the
 * results. JOB->view holds the choice for every processor that draws.
 */
#pragma once
enum { VIEW_FAR, VIEW_CLOSE, VIEW_BACK, VIEWS };
typedef struct {
    int16_t eye, lens;         // cm above the road and behind the middle of the car
    int16_t eye_q10, lens_q10; // the same in Q10 metres
    int16_t near, wall;        // from where on the road is exact, and where a wall on the road ends, in cm from the lens
    int16_t axle, pull;        // rows from the horizon to the rear axle, and how many of them a metre more takes
    int16_t zoom;              // size of things at the rear axle, 256 for the far camera
    int16_t beam[4];           // the headlights on the road: rows below the horizon, sideways, half width and height
} View;
static const View view_of[VIEWS]={
    {260,670,2662,6861,276,416,195,32,256,{70,46,115,42}},
    {210,540,2150,5530,150,326,208,52,339,{62,50,126,41}},
    {370,950,3789,9728,393,584,183,21,169,{82,39,97,43}},
};
#define VIEW (view_of+JOB->view)
// The row of the rear axle, on level ground.
#define AXLE_ROW(v) (JOB->horizon+(v)->axle-((JOB->camera_z*(v)->pull)>>10))
#define ZOOM(v,n) (((n)*(v)->zoom)>>8)
