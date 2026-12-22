/* SPDX-License-Identifier: Apache-2.0
 * The front end and the pause screen. W and S pick a row, A and D change it,
 * Space confirms. Phase 0 is the front end and phase 3 a paused race. */
#pragma once
enum { ROW_COURSE, ROW_LAPS, ROW_RIVALS, ROW_PAINT, ROW_START, FRONT_ROWS };
enum { PAUSE_RESUME, PAUSE_RESTART, PAUSE_QUIT, PAUSE_ROWS };
static int menu_row, menu_course, menu_loading, course_now;

static void menu_open(void) {
    mute();
    menu_course=course_now;
    menu_row=ROW_COURSE;
    menu_loading=0;
    JOB->phase=0;
}
static int menu_wrap(int value,int count) {
    return value<0?count-1:value>=count?0:value;
}
static void menu_paint(int step) {
#ifdef NSFU_RECORDS
    JOB->style=menu_wrap(JOB->style+step,paint_count(RECORDS->beaten));
    RECORDS->paint=JOB->style;
#else
    (void)step;
    JOB->style^=1;
#endif
}
static void menu_front(int down) {
    if(menu_loading) return;
    int step=!!(down&40)-!!(down&20);
    if(down&3) menu_row=menu_wrap(menu_row+((down&2)?1:-1),FRONT_ROWS);
    else if(step) {
        if(menu_row==ROW_COURSE) menu_course=menu_wrap(menu_course+step,disc_index->count);
        if(menu_row==ROW_LAPS) {
            JOB->selection=menu_wrap(JOB->selection-1+step,3)+1;
#ifdef NSFU_RECORDS
            RECORDS->laps=JOB->selection;
#endif
        }
#ifdef NSFU_MIRROR
        if(menu_row==ROW_RIVALS) JOB->next_pro^=1;
#endif
        if(menu_row==ROW_PAINT) menu_paint(step);
    } else if(down&(512|256)) {
        // One frame shows the notice before the drive takes over.
        if(menu_course!=course_now) menu_loading=1;
        else restart();
    }
}
static void menu_pause(int down) {
    if(down&3) menu_row=menu_wrap(menu_row+((down&2)?1:-1),PAUSE_ROWS);
    else if(down&512) {
        if(menu_row==PAUSE_RESTART) restart();
        else if(menu_row==PAUSE_QUIT) menu_open();
        else JOB->phase=driver.countdown?1:2;
    }
}
static void menu_line(int row,int y,const char *label) {
    int on=row==menu_row;
    if(on) { rect(38,y-4,244,18,0x24406b); rect(38,y-4,3,18,LEMON); }
    word(50,y,label,2,on?LEMON:WHITE);
}
static void menu_draw(void) {
    if(JOB->phase==3) {
        static const char *const rows[]={"RESUME","RESTART RACE","MAIN MENU"};
        rect(30,48,260,118,INK);
        rect(30,48,260,3,ICE);
        word(50,60,"PAUSED",3,WHITE);
        for(int i=0;i<PAUSE_ROWS;i++) menu_line(i,88+20*i,rows[i]);
        word(50,154,"W/S PICK   SPACE CONFIRM",1,ICE);
        return;
    }
    rect(0,0,320,240,INK);
    rect(0,38,320,2,PINK);
    word(38,14,"NSFU-BH",4,WHITE);
    menu_line(ROW_COURSE,58,"COURSE");
    word(150,58,disc_index->entry[menu_course].name,2,ICE);
    menu_line(ROW_LAPS,82,"LAPS");
    num(150,82,JOB->selection,1,2,ICE);
    menu_line(ROW_RIVALS,106,"RIVALS");
#ifdef NSFU_MIRROR
    word(150,106,JOB->next_pro?"PRO":"CLUB",2,ICE);
#endif
    menu_line(ROW_PAINT,130,"PAINT");
    num(150,130,JOB->style+1,1,2,ICE);
    menu_line(ROW_START,160,menu_loading?"LOADING":"START RACE");
    word(38,200,"W/S PICK   A/D CHANGE   SPACE START",1,ICE);
    word(38,212,"IN A RACE   E PAUSES",1,ICE);
}
