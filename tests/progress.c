/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include "profile.h"

int main(void) {
    Records p={0};
    record_open(&p);
    assert(!p.beaten && p.laps==1 && !p.paint && paint_count(p.beaten)==2);
    assert(record_index("1001")==0 && record_index("1008")==7);
    assert(record_index("2001")==8 && record_index("2008")==15 && record_index("1102")==16);
    assert(record_index("1109")==23 && record_index("2102")==24 && record_index("2109")==31);
    static const char *const others[]={"","0","1","10010","1000","1009","1101","1110","1201","1302","3001","TRAINING"};
    for (unsigned i=0;i<sizeof others/sizeof *others;i++) assert(record_index(others[i])==-1);
    assert(record_strip("1201")==0 && record_strip("1206")==2 && record_strip("1214")==5);
    assert(record_strip("2201")==6 && record_strip("2214")==11);
    static const char *const no_strips[]={"","1","12","120","1203","12011","1301","3201","1001"};
    for (unsigned i=0;i<sizeof no_strips/sizeof *no_strips;i++) assert(record_strip(no_strips[i])==-1);
    assert(record_yard("1301")==0 && record_yard("1302")==1 && record_yard("1308")==7);
    assert(record_yard("1309")==-1 && record_yard("2301")==-1 && record_yard("13")==-1 && record_yard("13021")==-1);
    record_finish(&p,32,1);
    record_finish(&p,-1,1);
    record_finish(&p,0,0);
    assert(p.finishes==0);
    record_finish(&p,0,2);
    assert(p.finishes==1 && p.beaten==0);
    for (int i=0;i<8;i++) {
        record_lap(&p,i,6000+i);
        record_lap(&p,i,7000);
        record_lap(&p,i,0);
        record_finish(&p,i,1);
        record_finish(&p,i,1);
        assert(trophies(p.beaten)==(unsigned)i+1);
        assert(paint_count(p.beaten)==(i>=3 ? 4u:3u));
    }
    p.paint=p.laps=3;
    record_open(&p);
    assert(p.wins==16 && p.finishes==17 && p.beaten==255 && p.paint==3 && p.laps==3);
    for (int i=0;i<8;i++) assert(p.best[i]==6000u+i);
    assert(!record_drift(&p,-1,42) && !record_drift(&p,16,42));
    assert(!record_drift(&p,0,486001));
    assert(record_drift(&p,0,500) && !record_drift(&p,0,499));
    assert(record_drift(&p,7,3300) && !record_drift(&p,7,3300));
    assert(p.wins==16 && p.finishes==17 && p.beaten==255);
    p.drift_best[1]=~0u;
    p.paint=p.laps=p.best[0]=~0u;
    record_open(&p);
    assert(!p.paint && p.laps==1 && !p.best[0] && p.best[1]==6001);
    assert(p.drift_best[0]==500 && p.drift_best[1]==0 && p.drift_best[7]==3300);

    // The other courses keep their own page and do not count for the paint.
    unsigned beaten=p.beaten, wins=p.wins;
    for (int i=8;i<32;i++) {
        assert(!record_won(&p,i) && !*record_best(&p,i));
        record_lap(&p,i,5000+i);
        record_finish(&p,i,1);
        assert(record_won(&p,i) && *record_best(&p,i)==5000u+i && record_drift(&p,i,700u+i)==(i<16));
    }
    assert(p.beaten==beaten && p.wins==wins+24 && p.best[7]==6007 && p.more_beaten==0xffffff);
    assert(p.more_best[0]==5008 && p.more_best[23]==5031 && p.more_drift[7]==715);
    *record_best(&p,31)=~0u;
    p.more_beaten=~0u;
    record_open(&p);
    assert(!p.more_best[23] && p.more_best[22]==5030 && p.more_beaten==0xffffff);

    // Every strip and drift track has a place of its own.
    for (int i=0;i<12;i++) for (int pro=0;pro<2;pro++) {
        assert(!*record_run(&p,i,pro));
        *record_run(&p,i,pro)=1500+2*i+pro;
    }
    for (int i=0;i<8;i++) for (int laps=1;laps<4;laps++) {
        assert(!*record_points(&p,i,laps));
        *record_points(&p,i,laps)=100*i+laps;
    }
    record_open(&p);
    assert(p.drag_best[0]==1500 && p.drag_best[1]==1501 && p.track_1302[2]==103 && !p.menu_car);
    for (int i=0;i<12;i++) for (int pro=0;pro<2;pro++) assert(*record_run(&p,i,pro)==1500u+2*i+pro);
    for (int i=0;i<8;i++) for (int laps=1;laps<4;laps++) assert(*record_points(&p,i,laps)==100u*i+laps);
    *record_run(&p,11,1)=*record_points(&p,7,3)=*record_points(&p,1,1)=~0u;
    record_open(&p);
    assert(!*record_run(&p,11,1) && !*record_points(&p,7,3) && !p.track_1302[0] && p.track_1302[1]==102);
    assert(p.more_best[0]==5008 && p.more_beaten==0xffffff);

    // A page from before these courses has zeroes behind its last word.
    Records old={0};
    old.magic=RECORD_MAGIC;
    old.laps=2;
    old.best[3]=4000;
    record_open(&old);
    assert(old.laps==2 && *record_best(&old,3)==4000 && !record_won(&old,20) && !*record_best(&old,20));
    assert(!old.options && !old.keys);

    // The options stay, except for what no version of the game writes.
    old.options=~0u;
    old.keys=0x76543201;
    record_open(&old);
    record_open_keys(&old,0);
    assert(old.options==OPTION_ALL && old.keys==0x76543201);
    // The cameras follow each other in both directions, and the other options stay as they are.
    for (unsigned rest=0;rest<=OPTION_ALL;rest++) if (!(rest&(OPTION_CLOSE|OPTION_BUMPER))) {
        assert(camera_choice(rest)==CAMERA_FAR && camera_choice(rest|OPTION_BUMPER|OPTION_CLOSE)==CAMERA_BUMPER);
        unsigned close=camera_turn(rest,1), bumper=camera_turn(close,1);
        assert(close==(rest|OPTION_CLOSE) && bumper==(rest|OPTION_BUMPER) && camera_turn(bumper,1)==rest);
        assert(camera_turn(rest,-1)==bumper && camera_turn(bumper,-1)==close && camera_turn(close,-1)==rest);
    }
    old.keys=0x76543211; // One key twice, and one not at all.
    record_open_keys(&old,0);
    assert(!old.keys);
    // The other four actions have a word among the extras. The two words only count together.
    static Extras more;
    old.keys=0x76583210;
    more.keys=0xba94;
    record_open_keys(&old,&more);
    assert(old.keys==0x76583210 && more.keys==0xba94);
    record_open_keys(&old,0); // A board without these keys cannot use the map.
    assert(!old.keys && more.keys==0xba94);
    record_open_keys(&old,&more);
    assert(!old.keys && !more.keys);
    more.keys=0x1ba98;
    record_open_keys(&old,&more);
    assert(!more.keys);

    // The usual keys mean what they are, and each action can take any key from another one.
    const KeyMap none={{0,0}};
    enum { PRESSED=1<<14 };
#define SAME(a,b) (a.word[0]==b.word[0] && a.word[1]==b.word[1])
    for (int pressed=0;pressed<PRESSED;pressed++) assert(keys_mean(none,pressed)==pressed && keys_mean(keys_usual,pressed)==pressed);
    for (int action=0;action<KEYS;action++) for (int key=0;key<KEYS;key++) {
        KeyMap map=key_give(none,action,key), back=key_give(map,key,key), again=key_give(map,action,action);
        assert(keys_valid(map) && key_for(map,action)==key && key_for(map,key)==action && SAME(map,none)==(action==key));
        for (int i=0;i<KEYS;i++) assert(i==action || i==key || key_for(map,i)==i);
        assert(SAME(back,none) && SAME(again,none)); // Back to the usual ones.
        assert(keys_mean(map,key_button[key])==key_button[action] && keys_mean(map,key_button[action])==key_button[key]);
        for (int pressed=0;pressed<PRESSED;pressed++) {
            int means=keys_mean(map,pressed);
            assert(keys_mean(map,means)==pressed && !((means^pressed)&(64|256))); // E and R stay where they are.
        }
    }
    KeyMap map=key_give(key_give(none,KEY_GAS,KEY_RESCUE),KEY_BRAKE,KEY_RESCUE);
    assert(key_for(map,KEY_BRAKE)==KEY_RESCUE && key_for(map,KEY_GAS)==KEY_BRAKE && key_for(map,KEY_RESCUE)==KEY_GAS);
    assert(keys_mean(map,1|2|512)==(1|2|512) && keys_mean(map,2|8)==(1|8) && !map.word[1]);
    map=key_give(map,KEY_HAND,KEY_NITROUS); // F pulls the hand brake now, and Shift opens the bottle.
    assert(keys_valid(map) && keys_mean(map,128)==PRESS_HAND && keys_mean(map,PRESS_HAND|PRESS_BACK)==(128|PRESS_BACK) && map.word[1]==0xba94);
    static const KeyMap wrong[]={{{0x76543218,0}},{{1,0}},{{0,0xba90}},{{0,0x1ba98}},{{0x76583210,0}},{{0x76583210,0xba98}}};
    for (unsigned i=0;i<sizeof wrong/sizeof *wrong;i++) assert(!keys_valid(wrong[i]));
    assert(keys_valid(none) && keys_valid(keys_usual));

    // The stick and the triggers belong to four keys, wherever the player puts these. A key without them goes all the way.
    static const unsigned full[4]={255u<<24,255u<<16,129,127};
    for (int action=0;action<KEYS;action++) {
        assert(!key_travel(none,action,0) && !key_travel(map,action,0));
        for (int key=0;key<4;key++) {
            assert(key_travel(none,action,full[key])==(action==key?256:0));
            assert(key_travel(map,action,full[key])==(key_for(map,action)==key?256:0));
        }
    }
    for (int i=1,last=0;i<256;i++) {
        int gas=key_travel(none,KEY_GAS,(unsigned)i<<24|0x7f00), brake=key_travel(none,KEY_BRAKE,(unsigned)i<<16|0x7f);
        assert(gas>last && gas==brake && gas<=i+1);
        last=gas;
    }
    for (int i=1,last=0;i<128;i++) {
        int right=key_travel(none,KEY_RIGHT,(unsigned)i|0xffff0000), left=key_travel(none,KEY_LEFT,(unsigned)(256-i)|0xffff0000);
        assert(right==left && right>=last+(i<120) && right<=256 && (right==256)==(i>=120));
        assert(!key_travel(none,KEY_LEFT,(unsigned)i) && !key_travel(none,KEY_RIGHT,(unsigned)(256-i)));
        last=right;
    }

    assert(!in_miles(0) && in_miles(1)==1 && in_miles(100)==62 && in_miles(161)==100 && in_miles(322)==200);
    return 0;
}
