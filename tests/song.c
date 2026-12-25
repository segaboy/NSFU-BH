/* SPDX-License-Identifier: Apache-2.0
 * Unpacks the sectors of a file as the ARM7 does it, for tests/test_songbank.py. */
#include <stdio.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include "../src/xa.h"

int main(void) {
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);
    _setmode(_fileno(stdout),_O_BINARY);
#endif
    static _Alignas(4) uint8_t sector[XA_SECTOR];
    while(fread(sector,XA_SECTOR,1,stdin)==1) {
        int past[2][2];
        int16_t side[2][XA_FRAME];
        xa_open(sector,past);
        for(int pair=0;pair<XA_PAIRS;pair++) {
            for(int i=0;i<2;i++) xa_frame(sector+XA_HEAD+XA_BYTES*(2*pair+i),past[i],side[i]);
            for(int i=0;i<XA_FRAME;i++) for(int k=0;k<2;k++) fwrite(&side[k][i],2,1,stdout);
        }
    }
    return 0;
}
