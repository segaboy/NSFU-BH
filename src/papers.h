/* SPDX-License-Identifier: Apache-2.0
 * The papers of the career: where the player stands in its four rankings,
 * the magazines with the player's car on the cover, the records of the
 * tracks, and the credits. Adapted from Michael Malura's re-nfsu,
 * engine/game/career.cpp, engine/game/magazines.cpp and
 * engine/game/car_reputation.cpp. See NOTICE. The changes are listed in
 * docs/papers.md. Nothing in here touches the board, so tests/papers.c runs
 * it on a PC too. scripts/papers.py writes the table. */
#pragma once
#include "career.h"
#include "parts.h"
#include "skin.h"
#include "sticker.h"

enum { PAPER_RACERS=64, PAPER_PAGES=4, PAPER_PLACES=10, PAPER_COURSES=64, PAPER_ROLL=24, PAPER_NONE=255 };
/* The magazines in the order of the PC game: those that an event brings, for nine parts of each level, for the first star, for looks
 * of each level, and for a record on a strip, a circuit, a drift track and a sprint. The game has four more for races on the
 * internet, which nobody can win any longer. */
enum { ISSUE_PARTS=11, ISSUE_STAR=14, ISSUE_LOOKS=15, ISSUE_RECORDS=19, ISSUES=23 };
#define ISSUE_ALL ((1u<<ISSUES)-1)

/* The cover of a magazine: the first sector of its picture, or zero without one, and the camera that sees the car. Two numbers of 16
 * bits are in each word of turn, see shape_aim(). light is a phase of the light. Behind the picture is the mask of blocks.h. */
enum { COVER_SECTORS=300, MASK_SECTORS=256 };
typedef struct { uint32_t lba, turn[6], light; } PaperCover;

typedef struct {
    uint32_t magic;
    uint16_t issues, rolls;         /* How many magazines there are, and how many sectors the credits have. */
    uint32_t credits, spare;        /* The first one of these. */
    uint8_t mode[PAPER_PAGES];      /* The kind of race that each page of the rankings is about, as in race.c. */
    char racer[PAPER_RACERS][12];
    /* Who stands where if this event is the last one that the player has won. The first place comes first. */
    uint8_t list[CAREER_SLOTS][PAPER_PAGES][PAPER_PLACES];
    uint8_t page[CAREER_SLOTS], place[CAREER_SLOTS]; /* Where a win puts the player, or PAPER_NONE. */
    uint8_t issue[CAREER_SLOTS];    /* The magazine that a win brings, or PAPER_NONE. */
    uint32_t record[PAPER_COURSES]; /* What to beat on each course of the disc: a time in 1/60 s, or the points in a lap of a drift track. */
    struct { char title[32], text[160]; } about[ISSUES];
    PaperCover cover[ISSUES];
} PaperTable;
#define PAPER_MAGIC 0x314e484eu     /* NHN1 */
_Static_assert(sizeof(PaperTable)==11700,"layout of the papers");

/* The player's place on a page of the rankings, or zero without one. It is the best that any event has brought. */
static inline int paper_place(const PaperTable *t,const volatile Career *c,int page) {
    int best=0;
    for(unsigned i=0;i<CAREER_SLOTS;i++)
        if(t->page[i]==page && career_won(c,i) && (!best || t->place[i]<best)) best=t->place[i];
    return best;
}
/* The event whose lists the rankings show: the last one in the table that the player has won. The final has those of the
 * event before it. */
static inline unsigned paper_last(const CareerTable *t,const volatile Career *c) {
    for(unsigned i=CAREER_SLOTS-1;i;i--)
        if(t->event[i].kind!=KIND_SAFETY && career_won(c,i)) return i==t->final?i-1:i;
    return 0;
}

/* The best places for stickers have the highest level: windows, sides, and the hood. */
static inline int paper_decal(const volatile uint32_t *s) {
    int found=0;
    for(int zone=0;zone<ZONES;zone++) {
        int layout=sticker_layout(s,zone), level=zone<ZONE_LEFT_DOOR?1:zone<ZONE_HOOD?2:3;
        for(int i=0;i<sticker_zone[zone].count[layout];i++) {
            unsigned maker=sticker_get(s,sticker_zone[zone].byte+i)&(STICKER_BLACK-1);
            if(maker && maker<STICKER_MARK && level>found) found=level;
        }
    }
    return found;
}
/* The four magazines for looks, a bit for each. The levels are in the order of style.h: ten parts of the body, paint, tint and
 * neon. Zero is how the car was built. */
static inline uint32_t paper_looks(const uint8_t level[STYLE_LOOKS],int vinyl,int decal) {
    static const uint8_t least[4][STYLE_LOOKS+1]={ /* Behind them the vinyls. */
        {1,1,1,1,0,1,0,0,1,0,0,1,1,1},{2,2,2,2,2,2,0,0,2,2,2,2,2,2},{3,3,3,0,3,3,3,3,3,3,3,3,3,3},{3,3,3,4,3,4,3,3,4,3,3,3,3,4}};
    uint32_t all=0;
    for(int n=0;n<4;n++) {
        int fine=vinyl>=least[n][STYLE_LOOKS] && (n>2 || decal>n || (n==2 && level[3]>2)); /* Stickers on the hood are as good as another hood. */
        for(int i=0;i<STYLE_LOOKS;i++) if(level[i]<least[n][i]) fine=0;
        if(fine) all|=1u<<n;
    }
    return all;
}
/* All magazines that events, parts and looks have brought by now, a bit for each. The stars are in Q8. */
static inline uint32_t paper_earned(const PaperTable *t,const volatile Career *c,unsigned parts,int stars,uint32_t looks) {
    uint32_t all=looks<<ISSUE_LOOKS;
    int least=3;
    for(unsigned i=0;i<CAREER_SLOTS;i++) if(t->issue[i]<ISSUE_PARTS && career_won(c,i)) all|=1u<<t->issue[i];
    for(int part=0;part<PARTS;part++) {
        int level=part_unique(parts,part)?3:(int)part_level(parts,part);
        if(level<least) least=level;
    }
    for(int n=0;n<least;n++) all|=1u<<(ISSUE_PARTS+n);
    return stars>>8?all|1u<<ISSUE_STAR:all;
}
/* The magazine for a new record on the hardest level, or zero. The kinds of race are those of race.c, and a knockout runs on a
 * circuit. The value is the time of the best lap or of the whole way, or the points in all laps of a drift. */
static inline uint32_t paper_record(const PaperTable *t,unsigned course,unsigned event,unsigned value,unsigned laps) {
    enum { CIRCUITS=0, KNOCKOUTS=2, DRIFTS=3, DRAGS=4, SPRINTS=5 };
    unsigned goal=course<PAPER_COURSES?t->record[course]:0;
    if(!goal || !value || (event==DRIFTS?value<=goal*laps:value>=goal)) return 0;
    if(event==DRAGS) return 1u<<ISSUE_RECORDS;
    if(event==CIRCUITS || event==KNOCKOUTS) return 1u<<(ISSUE_RECORDS+1);
    return event==DRIFTS?1u<<(ISSUE_RECORDS+2):event==SPRINTS?1u<<(ISSUE_RECORDS+3):0;
}

/* The credits: for each line its size and one, its letters and a zero. Another zero ends them. */
enum { ROLL_SPACE=1, ROLL_NAME, ROLL_HEAD, ROLL_TITLE };
static const uint8_t roll_high[]={0,16,20,26,40}; /* Pixels for a line of each size. */
static inline const uint8_t *roll_next(const uint8_t *p) {
    while(*p) ++p;
    return p+1;
}
/* The line before this one. first is the first of all. */
static inline const uint8_t *roll_back(const uint8_t *p,const uint8_t *first) {
    if(p==first) return p;
    --p;
    while(p>first && p[-1]) --p;
    return p;
}
