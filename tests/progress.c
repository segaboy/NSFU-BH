/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include "profile.h"

int main(void) {
    Records p={0};
    record_open(&p);
    assert(!p.beaten && p.laps==1 && !p.paint && paint_count(p.beaten)==2);
    assert(record_index("1001")==0 && record_index("1008")==7);
    assert(record_index("0")==-1 && record_index("10010")==-1 && record_index("1000")==-1);
    record_finish(&p,8,1);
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
    assert(!record_drift(&p,-1,42) && !record_drift(&p,8,42));
    assert(!record_drift(&p,0,486001));
    assert(record_drift(&p,0,500) && !record_drift(&p,0,499));
    assert(record_drift(&p,7,3300) && !record_drift(&p,7,3300));
    assert(p.wins==16 && p.finishes==17 && p.beaten==255);
    p.drift_best[1]=~0u;
    p.paint=p.laps=p.best[0]=~0u;
    record_open(&p);
    assert(!p.paint && p.laps==1 && !p.best[0] && p.best[1]==6001);
    assert(p.drift_best[0]==500 && p.drift_best[1]==0 && p.drift_best[7]==3300);
    return 0;
}
