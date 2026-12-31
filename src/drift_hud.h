/* SPDX-License-Identifier: Apache-2.0
 * Native-resolution ARM60 event display, using the existing PS1 font page.
 */
#pragma once

static const char *const event_tiers[]={"NO MEDAL","BRONZE","SILVER","GOLD"};
static const unsigned tier_ink[]={H_COOL,0x805733,0x6d7b80,H_GOLD};

static void h_slash(int x,int y,int w,int height,unsigned rgb) {
    int lift=height>>1;
    quad(rawxy(x+lift,y),rawxy(x+lift+w,y),rawxy(x,y+height),rawxy(x+w,y+height),rgb);
}

static void h_medals(int x,int y,int score) {
    const unsigned paint[]={0xed9456,0xbbddf2,0xffd041};
    int tier=drift_medal(score);
    for(int i=0;i<3;i++) h_slash(x+42*i,y,38,5,i<tier?paint[i]:0x354355);
}

static void h_points(int right,int y,int n,unsigned ink) {
    do {
        right-=17;
        h_big(right,y,n%10,ink);
        n/=10;
    } while(n);
}

static void h_attack(void) {
    int score=event.score, tier=drift_medal(score);
    int remaining=DRIFT_DURATION-event.ticks;
    unsigned color=remaining<=600?H_HOT:H_WHITE;
    h_corner(14,181,0);
    h_text(20,19,"DRIFT",0x458080);
    h_points(180,16,score,H_WHITE);
    h_medals(19,42,score);
    for(int i=0;i<3;i++) h_slash(156+8*i,42,4,5,i<tier?0xe1ffff:0x354355);
    h_corner(457,168,1);
    h_text(464,19,"LEFT",H_COOL);
    h_clock(537,19,remaining,color);
    h_line(468,41,144,2,0x354355);
    if(remaining>=25) h_line(468,41,remaining/25,2,remaining<=600?0xff6136:0x64edff);
    h_text(471,49,"BEST",H_COOL);
    h_number(610,49,personal,6,H_WHITE);

    // The track banner and turn cues keep their existing safe area.
    h_title();
    if(!option(OPTION_NO_LAPS)) h_line(252+JOB->progress,38,3,6,0xf2fcff);
    if(tier<3) {
        int target=tier==0?DRIFT_BRONZE:tier==1?DRIFT_SILVER:DRIFT_GOLD;
        h_text(19,52,event_tiers[tier+1],tier_ink[tier+1]);
        h_number(178,52,target,5,H_WHITE);
    } else h_text(19,52,"GOLD SECURED",H_GOLD);

    if(JOB->phase!=2) return;
    if(event.chain) {
        glow(8,36,84,20,0x001423);
        h_line(16,72,3,39,0x68edff);
        h_text(24,76,"LINK",H_COOL);
        h_char(72,76,'X',H_GOLD);
        h_big(85,72,event.multiplier,H_GOLD);
        h_number(171,77,event.chain,6,H_WHITE);
        // The cyan strip drains until the points become safe.
        h_line(24,97,144,4,0x28374d);
        if(event.grace) h_line(24,97,2*event.grace,4,event.multiplier>=4?0xffbf36:0x3eefff);
        for(int i=0;i<DRIFT_MAX_MULTIPLIER;i++)
            h_slash(24+29*i,104,25,4,i<event.multiplier?0xffbf36:0x344962);
    } else if(event.flash) {
        int bank=event.message==DRIFT_BANK;
        glow(8,36,84,13,bank?0x023334:0x470811);
        h_line(16,72,3,26,bank?0x65ffd2:0xff4c47);
        h_text(24,77,bank?"BANKED":"LOST",bank?0x438063:H_HOT);
        h_number(171,77,bank?event.banked:event.lost,6,H_WHITE);
    }
    if(gauges_off) return;
    if(JOB->drift>=16) {
        h_text(301,435,"SLIP",H_GOLD);
        int delta=bound(JOB->slip_angle>>6,-56,56);
        h_line(264,453,112,3,0x212b40);
        if(delta) h_line(320+(delta<0?delta:0),453,mag(delta),3,mag(delta)>=14?0xffcf52:0x708396);
    } else if(JOB->slip && JOB->speed>0) h_text(288,435,"DRAFT",H_COOL);
}

// After an event. With the menu, the line below the results leads there instead.
static void h_setup(int x,int y) {
    if(!hub_live()) h_text(x,y,"E  SETUP",H_WHITE);
}

// Compact pit board above the chase car, clear of the dial and radar.
static void h_event_menu(void) {
    int pause=JOB->phase==3;
    int tier=drift_medal(event.score);
    unsigned stripe=pause?0x55eafa:0xffcb45;
    h_line(158,58,324,190,0x071526);
    h_line(158,58,324,3,stripe);
    h_line(158,61,324,30,0x102c44);
    for(int i=0;i<3;i++) h_slash(435+i*11,68,6,15,i==2?stripe:0x3c6279);
    h_text(172,68,pause?"RACE SETUP":"DRIFT RESULTS",H_WHITE);
    h_text(301,68,CAR_NAME,H_COOL);
    if(pause) {
        h_line(164,95,312,23,0x194256);
        h_line(164,95,3,23,stripe);
        h_text(172,98,solo?"DRIFT":queued==SPRINT?"EVENT":"SPACE  EVENT",H_WHITE);
        h_text(330,98,solo?"TRACK":queued==ATTACK?"DRIFT ATTACK":queued==KNOCKOUT?"LAP KNOCKOUT":
               queued==SPRINT?"SPRINT":"CIRCUIT",H_GOLD);
        h_text(172,122,"F  RIVALS",H_COOL);
        h_text(316,122,JOB->next_pro?"PRO":"CLUB",H_WHITE);
        h_text(172,141,"A/D  PAINT",H_COOL);
        h_char(316,141,'1'+JOB->style,H_WHITE);
#ifdef NSFU_RECORDS
        h_char(329,141,'/',H_COOL);
        h_char(340,141,'0'+paint_count(RECORDS->beaten),H_WHITE);
#endif
        h_text(172,160,queued==ATTACK?"LIMIT":queued==KNOCKOUT || queued==SPRINT?"LAPS":"W/S  LAPS",H_COOL);
        if(queued==ATTACK) h_text(316,160,"60 SEC",H_WHITE);
        else if(queued==KNOCKOUT) h_text(316,160,"3",H_WHITE);
        else h_char(316,160,'0'+JOB->selection,H_WHITE);
        h_line(171,181,298,1,0x28455f);
        if(solo) {
            h_text(172,186,"SPEED AND ANGLE SCORE",H_WHITE);
            h_text(172,202,"WALLS BREAK THE SLIDE",H_COOL);
        } else if(queued==KNOCKOUT) {
            h_text(172,186,"FOUR STARTERS",H_WHITE);
            h_text(172,202,"LAST CAR OUT EVERY LAP",H_COOL);
        } else if(queued==ATTACK) {
            h_text(172,186,"BRAKE AND STEER",H_WHITE);
            h_text(172,202,"GO STRAIGHT TO BANK",H_COOL);
            h_text(381,186,"BEST",H_GOLD);
            h_number(457,202,personal,6,H_WHITE);
        } else {
            h_text(172,186,H_BEST,H_COOL);
            if(JOB->best) h_clock(172,202,JOB->best,H_WHITE);
            else h_text(172,202,"--:--.--",H_WHITE);
#ifdef NSFU_RECORDS
            h_text(325,186,"WINS",H_COOL);
            h_number(453,186,RECORDS->wins,6,H_WHITE);
            for(int i=0;i<8;i++) {
                h_line(325+16*i,207,13,5,(RECORDS->beaten&(1u<<i))?0xffce55:0x405e7a);
                if(i==circuit) h_line(325+16*i,214,13,2,0xffffff);
            }
#endif
        }
        h_text(172,226,"R  START EVENT",H_GOLD);
        h_text(365,226,"E  RESUME",H_WHITE);
    } else {
        h_text(172,103,"SCORE",H_COOL);
        h_points(459,98,event.score,H_WHITE);
        h_text(172,126,event_tiers[tier],tier_ink[tier]);
        h_medals(332,132,event.score);
        h_line(171,151,298,1,0x28455f);
        h_text(172,159,"BEST CHAIN",H_COOL);
        h_number(457,159,event.best_chain,6,H_WHITE);
        h_text(172,180,new_record?"NEW RECORD":"PERSONAL BEST",new_record?H_GOLD:H_COOL);
        h_number(457,180,personal,6,H_GOLD);
        h_text(172,202,tier==3?"GOLD TARGET MET":"NEXT MEDAL",H_COOL);
        if(tier<3) h_number(457,202,tier==0?DRIFT_BRONZE:tier==1?DRIFT_SILVER:DRIFT_GOLD,5,H_WHITE);
        h_text(172,226,"R  TRY AGAIN",H_GOLD);
        h_setup(366,226);
    }
}

static void h_ko_alert(void) {
    int id=knockout.last;
    int danger=driver.place==knockout.remaining;
    h_line(16,114,152,19,danger?0x601525:0x0b3653);
    h_text(21,116,danger?"AT RISK":"CARS LEFT",danger?H_WHITE:H_COOL);
    if(!danger) h_char(148,116,'0'+knockout.remaining,H_GOLD);
    else h_text(106,116,"LAST",H_GOLD);
    if((unsigned)id<3 && knockout.age[id]<120) {
        h_line(248,120,144,23,0x091928);
        h_line(248,120,3,23,0xff534a);
        h_text(260,124,lineup.name[id],H_GOLD);
        h_text(350,124,"OUT",H_HOT);
    } else if(danger && driver.checkpoint==2) {
        h_text(244,125,"PASS TO SURVIVE",H_HOT);
    }
}

static void h_ko_results(void) {
    int won=driver.place==1;
    h_line(185,88,270,124,0x071526);
    h_line(185,88,270,3,won?0x63ffdc:0xff5437);
    h_text(201,100,"LAP KNOCKOUT",H_COOL);
    h_text(201,124,won?"LAST CAR STANDING":"ELIMINATED",won?H_GOLD:H_HOT);
    h_big(415,119,driver.place,H_WHITE);
    h_text(201,150,"TIME",H_COOL);
    h_clock(355,150,JOB->elapsed,H_WHITE);
    h_line(198,174,239,1,0x28455f);
    h_text(201,184,"R  RETRY",H_GOLD);
    h_setup(341,184);
}

#ifdef NSFU_DRIFT_COURSE
static void h_drift_board(int x,int y) {
    int order[4]={3,0,1,2}, totals[4]={points[0],points[1],points[2],slide.score}, cars=1+lineup.rivals;
    for(int i=1;i<cars;i++) {
        int j=i,id=order[i];
        while(j && totals[order[j-1]]<totals[id]) {order[j]=order[j-1]; --j;}
        order[j]=id;
    }
    for(int i=0;i<cars;i++,y+=18) {
        int id=order[i];
        if(id==3) h_line(x,y,176,17,0x124563);
        unsigned ink=id==3?H_WHITE:H_COOL;
        h_char(x+3,y,'1'+i,id==3?H_GOLD:ink);
        h_text(x+21,y,id==3?player_name:lineup.name[id],ink);
        h_number(x+169,y,totals[id],6,ink);
    }
}
static void h_track(void) {
    h_corner(14,181,0);
    h_text(20,19,"DRIFT",H_COOL);
    h_points(182,16,slide.score,H_WHITE);
    if(JOB->phase<=2 && !option(OPTION_NO_PLACES)) {
        glow(8,22,88,9*(1+lineup.rivals),0x070e22);
        h_drift_board(16,44);
    }
    if(!option(OPTION_NO_LAPS)) {
        h_corner(462,163,1);
        h_text(470,19,"LAP",H_COOL);
        h_big(553,16,bound(driver.lap+1,1,JOB->laps),H_WHITE);
        h_char(572,20,'/',H_WHITE);
        h_char(585,20,'0'+JOB->laps,H_WHITE);
        h_shade(462,44,162,26);
        h_text(471,48,"BEST",H_COOL);
        h_number(611,48,personal,6,H_WHITE);
        h_title();
    }
    if(JOB->phase!=2) return;
    if(slide.grace || slide.flash) {
        int live=slide.grace>0, bank=slide.message==1;
        unsigned ink=live?(slide.valid?H_GOLD:H_WHITE):bank?0x40806a:H_HOT;
        h_line(231,119,178,29,0x071526);
        h_text(241,125,live?(slide.valid?"DRIFT":"SLIDE"):bank?"BANKED":"LOST",ink);
        if(live) {
            h_char(298,125,'X',H_GOLD);
            h_big(310,121,slide.multiplier,H_GOLD);
        }
        h_number(399,125,live?slide.chain:bank?slide.banked:slide.lost,6,ink);
        if(live) h_line(234,145,slide.grace*9,3,slide.valid?0xffce55:0x64edff);
    }
    if(gauges_off) return;
    int angle=bound(JOB->slip_angle>>7,-46,46);
    h_line(274,451,92,3,0x263752);
    if(angle) h_line(320+(angle<0?angle:0),451,mag(angle),3,slide.gaining?0xffb42b:0x48beef);
}
static void h_track_results(void) {
    h_line(187,68,266,172,0x071526);
    h_line(187,68,266,3,driver.finish==1?0xffcb45:0x62ddff);
    h_text(211,80,driver.finish==1 && lineup.rivals?"DRIFT WINNER":"DRIFT RESULTS",H_GOLD);
    h_drift_board(230,104);
    h_text(204,184,new_record?"NEW RECORD":"BEST SLIDE",H_COOL);
    h_number(431,184,new_record?personal:slide.best_chain,6,H_WHITE);
    h_text(204,214,"R  RETRY",H_GOLD);
    h_setup(344,214);
}
#endif
