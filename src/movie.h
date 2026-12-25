/* SPDX-License-Identifier: Apache-2.0
 * The movies of board v22. The race program on the ARM60 starts them, lets
 * the media drive bring their pictures into the memory of the PlayStation,
 * and shows each picture when its time has come. movie.py on the R3000A does
 * the rest: it unpacks them for the motion decoder and moves what comes back
 * into the video memory. Both share the desk below.
 * scripts/moviebank.py packs the pictures and reads the numbers of this file. */
#pragma once
#include <stdint.h>

/* Places in the memory of the PlayStation. Below the desk is the job that the R3000A has in a race, see workers.py. */
#define MOVIE_DESK 0x100u
#define MOVIE_PLAYER 0x200u        /* The program of movie.py, */
#define MOVIE_TABLES 0xc00u        /* the two tables of the motion decoder, */
#define MOVIE_CODES 0x1000u        /* and the one that unpacks a picture. */
#define MOVIE_RUNS 0x20000u        /* What the decoder reads, for two pictures, */
#define MOVIE_PICTURES 0x40000u    /* and the two pictures that it has written. */
#define MOVIE_RING 0x100000u       /* The sectors from the disc. */
enum { MOVIE_RING_BYTES=1<<20, MOVIE_RUNS_BYTES=1<<16, MOVIE_PICTURE_BYTES=1<<18 };

typedef struct {
    /* From the race program. */
    unsigned want;                 /* The number of this start, or zero to stop. All of the others are ready before it. */
    unsigned fed;                  /* The bytes of the movie that the ring has had so far. */
    unsigned shown;                /* The pictures that have been on the screen, with the one that is there now. */
    unsigned count;                /* All of its pictures. */
    unsigned squares, columns;     /* Of each picture: its squares of 16 pixels, and how many of them are side by side. */
    unsigned sliced, whole;        /* The words in one column of squares and in all of them, in units of 32. */
    unsigned corner, size, blocks; /* For the PS1's GPU: where a picture starts, and how large a column of it is. */
    /* From the player. */
    unsigned works;                /* The start that it is busy with. At zero nobody but the race program uses the GPU. */
    unsigned used;                 /* The bytes that the drive may write over. */
    unsigned ready;                /* The pictures that are in the video memory. */
    unsigned words, words1;        /* Its own notes: the length of what the decoder reads, */
    unsigned end;                  /* the end of it, */
    unsigned keep, keep1;          /* and two registers of the job that it has left. */
    /* From the race program, for its checks: the pictures so far whose time had come before they were there. */
    unsigned late;
} MovieDesk;
_Static_assert(sizeof(MovieDesk)<=MOVIE_PLAYER-MOVIE_DESK,"the movie player lies on its desk");

/* A movie is a row of pictures, each with this in front of a bitstream of the PlayStation's second kind. None of them
 * goes over the end of the ring. Zero bytes say that the next one is at the start of the ring. */
typedef struct {
    unsigned bytes;                /* With this. A multiple of four. */
    uint16_t words, kind;          /* What it gives the motion decoder, in words, and 0x3800. */
    uint16_t scale, version;       /* The picture's quantizer, and two. */
} MoviePicture;
