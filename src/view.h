/* SPDX-License-Identifier: Apache-2.0
 * The cameras. All of them look straight ahead. The close one is lower
 * by the same ratio, so the wheels of the player's car stay near their row of
 * the picture. After the finish the menu falls back to the third one, because
 * the cars lie above every letter: from there even a tall roof stays below the
 * results. The last one looks from the car itself, turns with it and does not
 * see it. The PC game calls that a bumper cam. It has a wider lens there, so
 * here it stands a little farther back. The one for a jump stands at the
 * roadside instead, looks back along the road and sees the car fly, see
 * jumps.h. JOB->view holds the choice for every processor that draws.
 */
#pragma once
enum { VIEW_FAR, VIEW_CLOSE, VIEW_BACK, VIEW_BUMPER, VIEW_JUMP, VIEWS };
/* What the ST018 needs too. All in cm, the lens counts from the middle of the player's car. */
typedef struct {
    int16_t eye, lens; // above the road, and behind the car
    int16_t near;      // from where on the road is exact
    int16_t fine;      // from which width on the screen, in pixels, half the road takes eight tiles
    int16_t field;     // from where on a car of the field shows, by its middle
    int16_t beside;    // and how much farther from the axis than from the lens
    int16_t clip;      // the depth at which its corners stop
} View;
static const View view_of[VIEWS]={
    {260,670,276,32767,370,180,175},
    {210,540,150,32767,370,180,175},
    {370,950,393,32767,370,180,175},
    {100,-60,20,1640,-85,400,100},
    {110,-1,20,1640,-25,400,100},
};
#define VIEW (view_of+JOB->view)
/* What only the ARM60 needs. */
typedef struct {
    int16_t eye_q10, lens_q10; // of the view, in Q10 metres
    int16_t wall;              // where a wall on the road ends, in cm from the lens
    int16_t axle, pull;        // rows from the horizon to the rear axle, and how many of them a metre more takes
    int16_t zoom;              // size of things at the rear axle, 256 for the far camera
    int16_t beam[4];           // the headlights on the road: rows below the horizon, sideways, half width and height
} Frame;
__attribute__((unused)) static const Frame frame_of[VIEWS]={
    {2662,6861,416,195,32,256,{70,46,115,42}},
    {2150,5530,326,208,52,339,{62,50,126,41}},
    {3789,9728,584,183,21,169,{82,39,97,43}},
    {1024,-614,100,0,0,0,{84,62,170,60}},
    {1126,0,160,0,0,0,{0,0,0,0}},
};
#define FRAME (frame_of+JOB->view)
// The row of the rear axle, on level ground.
#define AXLE_ROW(v) (JOB->horizon+(v)->axle-((JOB->camera_z*(v)->pull)>>10))
#define ZOOM(v,n) (((n)*(v)->zoom)>>8)
