/* SPDX-License-Identifier: Apache-2.0
 * One boot for every course, on board v22. The media drive holds one race
 * program per course, with its scenery, and one mesh per car. A loader and
 * the session below live in race RAM that no race program uses.
 * scripts/hub.py writes the disc and the first session. Without a session,
 * as on board v19, a race program goes straight to its race. */
#pragma once
#include "voices.h"
#include "xa.h"

#define HUB_PLAYERS 0x198000u      /* The save pages of all players, with that of the one who plays at their end. See players.h. */
#define HUB_LOADER 0x1b0000u
#define HUB_SESSION 0x1b1000u
#define HUB_RUN 0x1b1180u          /* The event of the career on its way. See career_race.h. */
#define HUB_CATALOGUE 0x1b2000u
#define HUB_SKIN 0x1a1000u         /* What mixes the picture on the paint of a car with vinyls. See livery.h. */
#define HUB_STYLE 0x1a4800u        /* What the races pay in style points, and what these are good for. See style.h. */
#define HUB_MAKERS 0x1a5800u       /* The makers of the stickers. */
#define HUB_VINYLS 0x1a9000u       /* The vinyls and stickers that fit the car on display. */
#define HUB_CAREER 0x1b8000u       /* The career's table of events. See career.h. */
#define HUB_SHAPES 0x1be800u       /* The blocks that the car on display can wear. Behind the looks. */
#define HUB_CAST 0x1bf800u         /* The other cars that the disc has for the races. */
#define HUB_KIT 0x1c0000u          /* The car being fitted: body, then its tunes. */
#define HUB_ROWS 0x1c3000u         /* Behind them, the sectors with its mix of parts. See parts.h. */
#define HUB_TEXT 0x1c4000u         /* A sector with the briefings of four events. */
#define HUB_SOUNDS 0x1c5000u       /* The groups of sounds that the disc has for the cars. */
#define HUB_SONGS 0x1c5800u        /* The songs. */
#define HUB_MOVIES 0x1c6000u       /* The movies. */
#define HUB_STREETS 0x1c7000u      /* Both programs of the ST018, for the street ahead and for the look back. */
#define HUB_STREETS_END 0x1cea00u
#define HUB_RIMS 0x1d0000u         /* The rims of the player's car without their paint. See rims.h. */
#define HUB_PAPERS 0x1e0000u       /* The rankings and magazines of the career, and the records of the tracks. See papers.h. */
#define HUB_CREDITS 0x1e3000u      /* The credits, once the player has asked for them. */
#define HUB_STATE_END 0x18f000u    /* Race state that a new program expects to be zero. */
#define HUB_STACK 0x1ffff0u
#define HUB_MAGIC 0x3142484eu      /* "NHB1" */
#define HUB_DRIVE(reg) PORT(0x1a000000u+(reg))

enum { HUB_PARTS=6, HUB_COURSES=64, HUB_CARS=24, HUB_TUNES=4, HUB_POINTS=96,
       HUB_BODY_BYTES=8192, HUB_TUNE_BYTES=1024, HUB_PENDING=8, HUB_ANY=255,
       HUB_SURFACE=2, HUB_PICTURES=5,  /* Parts of a course: the texture pages and what they are loaded from. */
       HUB_OWN=HUB_TUNES };        /* The tune behind the last one is the player's own mix of parts. */

/* A run of sectors and the memory that it belongs in. */
typedef struct { unsigned lba,sectors,target,offset; } HubLoad;
typedef struct {
    char name[8], title[24];
    unsigned event;                /* The first event of race.c that it carries. */
    unsigned metres, points;
    HubLoad part[HUB_PARTS];       /* The race program, then its scenery. */
    uint8_t map[HUB_POINTS][2];
} HubCourse;
typedef struct {
    char name[12];
    unsigned tunes;
    HubLoad mesh, kit, mixes;      /* Without a table of parts, mixes has no sectors. */
    HubLoad shapes;                /* The list of its blocks. Without one the car is its mesh. */
    HubLoad vinyls;                /* The list of its vinyls and stickers, which only a car of blocks can have. */
} HubCar;
/* The blocks of shape.h to choose from. The first of each kind is the stock one. */
enum { HUB_KINDS=11, HUB_BRANDS=16, HUB_SHAPES_MOST=484 };
typedef struct {
    unsigned magic, target;        /* The drive's number for the memory of the PVR2. */
    uint16_t first[HUB_KINDS+1];   /* Where each kind starts. The last number is the end of all. */
    char brand[HUB_BRANDS][12];
    struct {
        unsigned lba;              /* Zero is a part that nobody sees, like no spoiler. */
        uint16_t sectors;
        uint8_t level, brand;
    } shape[HUB_SHAPES_MOST];
} HubShapes;
#define SHAPES ((const HubShapes *)HUB_SHAPES)
#define SHAPES_MAGIC 0x3153484eu   /* "NHS1" */
/* The vinyls to choose from, in the order of their numbers and so of their groups. Each is one layer of skin.h.
 * Behind them come the places for the stickers of sticker.h. Each has a picture for every row of a maker. */
enum { HUB_VINYLS_MOST=512, HUB_VINYL_GROUPS=18, HUB_PLACES=84, HUB_PIECES=512, HUB_PANE_SECTORS=2 };
typedef struct {
    unsigned magic, target;        /* The drive's number for the memory of the PVR2. */
    unsigned lines[2];             /* The lines of the doors, which lie on all layers, and the ones of a wide body if it has others:
                                    * the first sector, and in the lowest eight bits how many there are. */
    unsigned count;                /* How many vinyls follow. */
    struct {
        char name[14];
        uint16_t number;           /* The same one on every car, counted from one. */
        unsigned lba;
        uint8_t sectors, inks:4, level:4; /* How many colors it takes, and its level as a look of the career. */
        uint8_t group, unlock;     /* Its kind, and the row of the career that unlocks it, or zero. */
    } vinyl[HUB_VINYLS_MOST];
    unsigned pane[2];              /* The first sector of the pictures for its windshield and its rear window, or zero without one. */
    unsigned stickers;             /* The same for the pictures of all places on its paint. */
    uint16_t first[HUB_PLACES+2];  /* Where the pieces of each place start. The number behind the last one is the end of all. */
    struct { unsigned at, bytes; } place[HUB_PLACES]; /* Where its pictures start behind that sector, and how long each is. */
    struct {
        unsigned at;               /* The first word in the picture of skin.h. */
        uint8_t wide, high;        /* In words of a sticker, and in rows. */
        uint16_t spare;
    } piece[HUB_PIECES];
} HubVinyls;
#define VINYLS ((const HubVinyls *)HUB_VINYLS)
#define VINYLS_MAGIC 0x3156484eu   /* "NHV1" */
/* The makers whose stickers the cars can have. */
enum { HUB_MAKERS_MOST=96 };
typedef struct {
    unsigned magic, target;
    uint16_t count, rows;          /* How many there are, and how many pictures each place has. */
    unsigned spare;
    struct {
        char name[14];
        uint8_t row[2];            /* Its pictures in white and in black. The first one of every place is a frame. */
        unsigned cars;             /* A bit for each car that it has built, and the last one if a career starts with it. */
        uint32_t color[2][16];     /* For sticker_open(). */
    } maker[HUB_MAKERS_MOST];
} HubMakers;
#define MAKERS ((const HubMakers *)HUB_MAKERS)
#define MAKERS_MAGIC 0x314d484eu   /* "NHM1" */
#define MAKER_OFFERED (1u<<31)
/* The cars that the rivals of the PC game drive, and then its traffic. Each is a page of pictures and a list for field.h. */
enum { HUB_RIDES=253, HUB_RIDE_SECTORS=75, HUB_RIDERS=6 };
typedef struct {
    unsigned where;                /* The first sector, and above bit 24 its model: the number in the garage, or one above HUB_CARS. */
    unsigned mark;                 /* Its colour on the map, and above bit 24 how often it comes in the traffic. */
} HubRide;
typedef struct {
    unsigned magic, target;        /* The drive's number for the memory of the PVR2. */
    uint16_t rivals, traffic;
    unsigned weight;               /* Of the whole traffic. */
    HubRide ride[HUB_RIDES];
} HubCast;
#define CAST ((const HubCast *)HUB_CAST)
#define CAST_MAGIC 0x3146484eu     /* "NHF1" */
/* The groups of sounds of voices.h to choose from: the one that every race needs, the engines of the others, those of
 * the player by family and level, the tyres for the road and for a drift in two kinds each, and two kinds of nitrous. */
enum { HUB_BANKS=24 };
typedef struct { unsigned lba, sectors; } HubBank;
typedef struct {
    unsigned magic, target;        /* The drive's number for the memory of the sound chip. */
    unsigned at[SOUND_GROUPS];     /* Where each group goes. */
    HubBank bank[HUB_BANKS];
    uint8_t family[HUB_CARS];      /* The engine of each car. */
} HubSounds;
#define SOUNDS ((const HubSounds *)HUB_SOUNDS)
#define SOUNDS_MAGIC 0x3141484eu   /* "NHA1" */
/* The songs. Those for the races come first. */
enum { HUB_SONGS_MOST=28 };
typedef struct {
    unsigned magic, target;        /* The drive's number for the memory of the sound chip. */
    uint16_t count, menu;          /* How many there are, and the first one for the menu. */
    unsigned spare;
    struct {
        unsigned lba;
        uint16_t sectors;
        uint8_t level, spare;      /* How loud it is played, so that none is louder than the others. */
        char title[32], artist[32];
    } song[HUB_SONGS_MOST];
} HubSongs;
#define SONGS ((const HubSongs *)HUB_SONGS)
#define SONGS_MAGIC 0x324d484eu    /* "NHM2" */
/* The movies. Those for the start of the game come first, in their order. */
enum { HUB_MOVIES_MOST=32, HUB_SCENES=16, HUB_FIRSTS=3 };
typedef struct {
    unsigned magic, target, sound; /* The drive's numbers for the memory of the PlayStation and that of the sound chip. */
    uint8_t count, intro;          /* How many there are, and how many of them play at the start. */
    uint8_t first[HUB_FIRSTS];     /* What plays only once in a career, counted from one: see movies.h. */
    uint8_t spare[3];
    uint8_t scene[HUB_SCENES][4];  /* An event of the career, and what plays before its race, after a win and after a loss. */
    struct {
        unsigned lba, sectors;     /* Its pictures, */
        unsigned sound;            /* the first sector of its sound, */
        uint16_t sounds, pictures; /* and how many sectors and pictures these are. */
        uint8_t columns, rows, level, spare; /* The squares of a picture, and how loud the sound is played. */
        char title[32];
    } movie[HUB_MOVIES_MOST];
} HubMovies;
#define MOVIES ((const HubMovies *)HUB_MOVIES)
#define MOVIES_MAGIC 0x314b484eu   /* "NHK1" */
typedef struct {
    unsigned magic, sectors, courses, cars;
    HubCourse course[HUB_COURSES];
    HubCar car[HUB_CARS];
    HubLoad career, briefings;     /* Without a career, career has no sectors. */
    HubLoad looks;                 /* The colors of looks.h, in the same way. */
    HubLoad room[3];               /* A picture for each camera of room.h, if the cars have blocks. */
    HubLoad cast;                  /* Without it, every race has the cars of the first images. */
    HubLoad style;                 /* The table of style.h. Without it, a race pays no points. */
    HubLoad makers;                /* Without them, no car has stickers. */
    HubLoad sounds;                /* Without them, the sound chips go on as on board v19. */
    HubLoad songs;                 /* Without them, the port's own tune is the only music. */
    HubLoad movies;                /* Without them, there are none. */
    HubLoad papers;                /* The same for these. */
} HubCatalogue;
enum { HUB_INDEX_SECTORS=(sizeof(HubCatalogue)+2047)/2048 };
typedef struct {
    unsigned magic;
    unsigned boots, frames, late;  /* Programs started, and the totals of the finished ones. */
    unsigned racing;               /* The next program skips the menu. */
    unsigned course, wanted;       /* In memory, and asked of the loader. */
    unsigned event, pro;
    unsigned car, tune;            /* The player's choice. */
    unsigned mesh, mesh_car;       /* Offset in PVR2 memory of the mesh on display, and its car. */
    unsigned kit_car;              /* Whose parts lie at HUB_KIT. */
    unsigned fitted;               /* Whose tune the race reads, as front_choice() says it. */
    unsigned error;                /* Drive error of the last load. */
    unsigned have[HUB_PARTS];      /* First sector of each part in memory. */
    unsigned worn, second;         /* The blocks on display, as in blocks.h. */
    unsigned shapes_car;           /* Whose blocks are listed at HUB_SHAPES. */
    unsigned block[2][HUB_KINDS];  /* First sector of each block in the memory of the PVR2. */
    unsigned next[HUB_RIDERS];     /* The other cars of the next race: their places in HubCast, counted from one. */
    unsigned ride[HUB_RIDERS];     /* The ones in the memory of the PVR2. */
    unsigned rides;                /* How many were loaded so far. */
    unsigned skin;                 /* Where the picture on the paint lies in the memory of the PVR2, or zero. */
    unsigned swapped;              /* A bit for each kind of block, and behind them the same for the second row: its paint has its places on that picture. */
    unsigned pane[2];              /* What the windshield of the body in each row shows, and above eight bits the rear window. See panes.h. */
    unsigned sound[SOUND_GROUPS];  /* The first sector of each group in the sound memory, or zero. See sounds.h. */
    unsigned song, song_place;     /* The one that plays, counted from one, and for which place it was chosen. See songs.h. */
    unsigned song_fed, song_busy;  /* Its sectors that the drive has read so far, and those on their way. */
    unsigned song_shown;           /* The pictures since it started. */
    unsigned intro;                /* The first program begins with the movies for the start of the game. */
    unsigned bare;                 /* The player has put the instruments away with the display key. */
    unsigned rims[2];              /* The paint of the rims and of the calipers behind them in each row of blocks. See rims.h. */
    unsigned track[2];             /* How much further out than usual the wheels in each row stand, for a wide body: those in front, and above bit 16 the rear ones. */
    unsigned other;                /* Another player is here. The next program looks at their page like the first one does. */
} HubSession;

#define HUB ((volatile HubSession *)HUB_SESSION)
#define HUB_DISC ((const HubCatalogue *)HUB_CATALOGUE)
_Static_assert(sizeof(HubCourse)==332 && sizeof(HubCar)==96 && sizeof(HubShapes)==4096 && sizeof(HubVinyls)==17260 && sizeof(HubMakers)==14224,"catalogue layout");
_Static_assert(HUB_VINYLS+sizeof(HubVinyls)<=HUB_LOADER,"the vinyls reach the loader");
_Static_assert(HUB_MAKERS+sizeof(HubMakers)<=HUB_VINYLS,"the makers reach the vinyls");
_Static_assert(HUB_SHAPES+sizeof(HubShapes)<=HUB_CAST && HUB_CAST+sizeof(HubCast)<=HUB_KIT,"the blocks or the other cars reach the kit");
_Static_assert(HUB_SESSION+sizeof(HubSession)<=HUB_RUN,"the session reaches the career");
_Static_assert(HUB_CATALOGUE+HUB_INDEX_SECTORS*2048<=HUB_CAREER,"the catalogue reaches the career");
_Static_assert(HUB_KIT+HUB_BODY_BYTES+HUB_TUNES*HUB_TUNE_BYTES<=HUB_ROWS,"the kit reaches the parts");
_Static_assert(HUB_BANKS==2+ENGINE_FAMILIES*ENGINE_LEVELS+4+2,"the groups of sounds");
_Static_assert(sizeof(HubMovies)<=2048,"the movies");
_Static_assert(sizeof(HubSongs)<=2048 && XA_SECTOR==2048 && SOUND_SONG+SONG_RING*XA_SECTOR<=SOUND_FIRST,"the songs");

/* What a finished race program says about itself. The builder reads it. */
typedef struct {
    char magic[8], name[8];
    unsigned event, count, map;    /* map is the address of radar_nodes. */
} HubProgram;

/* The drive copies sectors on its own. Start one read, then poll. */
static void hub_start(const HubLoad *part,unsigned target,unsigned offset) {
    HUB_DRIVE(0x10)=part->lba; HUB_DRIVE(0x14)=part->sectors;
    HUB_DRIVE(0x18)=target; HUB_DRIVE(0x1c)=offset;
    FENCE();
    HUB_DRIVE(0x20)=1;
}
/* Zero, a drive error, or HUB_PENDING while the last command still runs. */
static unsigned hub_result(void) {
    if(HUB_DRIVE(0x04)&1) return HUB_PENDING;
    FENCE();
    return HUB_DRIVE(0x08);
}
static unsigned hub_wait(void) {
    unsigned error;
    while((error=hub_result())==HUB_PENDING) IDLE();
    return error;
}
static unsigned hub_read(const HubLoad *part) {
    unsigned error=0;
    for(int i=0;i<3;i++) {
        hub_start(part,part->target,part->offset);
        error=hub_wait();
        if(!error) break;
    }
    return error;
}
