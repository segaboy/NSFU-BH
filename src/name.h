/* SPDX-License-Identifier: Apache-2.0
 * The player's name, and the letters to choose from. It is a zero for each
 * empty place. Nothing in here touches the board, so tests/papers.c runs it
 * on a PC too. */
#pragma once
enum { NAME_LONGEST=8, NAME_BYTES=12 };
enum { NAME_COLUMNS=10, NAME_KEYS=40, NAME_ERASE=28, NAME_DONE=29 }; /* The keyboard on the page, and its two keys that are no letters. */
static const char name_key[NAME_KEYS+1]="ABCDEFGHIJKLMNOPQRSTUVWXYZ- <>0123456789";

static inline int name_length(const volatile char *name) {
    int n=0;
    while(n<NAME_LONGEST && name[n]) ++n;
    return n;
}
static inline void name_clear(volatile char *name) { for(int i=0;i<NAME_BYTES;i++) name[i]=0; }
/* A damaged save file may hold anything. */
static inline void name_check(volatile char *name) {
    int length=name_length(name);
    for(int i=0;i<NAME_BYTES;i++) {
        int c=name[i];
        if(i<length?!((c>='A' && c<='Z') || (c>='0' && c<='9') || c=='-' || (c==' ' && i)):c) { name_clear(name); return; }
    }
}
/* What a key of the page does. Returns zero if it does nothing. */
static inline int name_press(volatile char *name,int key) {
    int length=name_length(name), c=name_key[key];
    if(key==NAME_ERASE) {
        if(!length) return 0;
        name[length-1]=0;
        return 1;
    }
    if(key==NAME_DONE || length==NAME_LONGEST || (c==' ' && !length)) return 0;
    name[length]=(char)c;
    return 1;
}
/* Nobody sees the spaces at its end. */
static inline void name_trim(volatile char *name) {
    for(int n=name_length(name);n && name[n-1]==' ';n--) name[n-1]=0;
}
