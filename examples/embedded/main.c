/* SPDX-License-Identifier: Apache-2.0
 * Exercise one NSFU-BH board session without a CLI process or physical input.
 */
#include <boothush/board.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t rgb[640 * 480 * 3];
static int16_t pcm[BH_BOARD_AUDIO_CAPACITY];

/* The RaceBus prefix in src/board.h stores little-endian signed words. */
static int32_t word(const uint8_t *p, size_t i) {
    p += 4 * i;
    return (int32_t)(p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24);
}

static int session(bh_board *b, uint32_t drive, uint32_t turn, unsigned long duration) {
    bh_board_state s = {0};
    bh_board_result r;
    uint8_t race[32 * 4];
    uint64_t samples = 0;
    uint32_t sound = 2166136261u, picture = 2166136261u;
    size_t count = 0;
#define CHECK(call) do { r = (call); if (r != BH_BOARD_OK) { \
    fprintf(stderr, "%s failed (%d) %s\n", #call, (int)r, bh_board_last_error(b)); \
    return 1; } } while (0)
    s.size = sizeof s;
    CHECK(bh_board_get_state(b, &s));
    if (s.width != 640 || s.height != 480 || s.audio_rate != BH_BOARD_AUDIO_RATE ||
        ((drive | turn) & ~s.button_mask)) {
        fprintf(stderr, "Expected NSFU-BH video, audio and controls\n");
        return 1;
    }
    for (unsigned long ms = 0; ms < duration; ms += 20) {
        uint32_t buttons = drive | (ms >= 3700 ? turn : 0);
        if (!ms || buttons != s.buttons) CHECK(bh_board_set_buttons(b, buttons));
        unsigned long end = ms + 20 < duration ? ms + 20 : duration;
        CHECK(bh_board_run_until(b, end * UINT64_C(1000), 10000000, 5000));
        CHECK(bh_board_read_pcm(b, pcm, BH_BOARD_AUDIO_CAPACITY, &count));
        samples += count;
        for (size_t j = 0; j < count; ++j)
            sound = (sound ^ (uint16_t)pcm[j]) * 16777619u;
        CHECK(bh_board_get_state(b, &s));
    }
    CHECK(bh_board_read_bank(b, "3do.dram_2m", 0x180000, race, sizeof race));
    CHECK(bh_board_read_rgb24(b, rgb, sizeof rgb, &count));
    if (count != sizeof rgb || !s.publications || !s.controls_reads || !samples ||
        word(race, 23) || word(race, 1) < 1 || word(race, 1) > 5) {
        fprintf(stderr, "Missing output or invalid race state (phase %d, fault %d)\n",
                (int)word(race,1), (int)word(race,23));
        return 1;
    }
    for (size_t j = 0; j < count; ++j)
        picture = (picture ^ rgb[j]) * 16777619u;
    printf("{\"lock_sha256\":\"%s\",\"guest_us\":%" PRIu64 ",\"ticks\":%" PRIu64
           ",\"frames\":%" PRIu64 ",\"last_rgb_fnv32\":\"%08" PRIx32 "\""
           ",\"samples\":%" PRIu64 ",\"pcm_word_fnv32\":\"%08" PRIx32 "\""
           ",\"reads\":%" PRIu64 ",\"trace_dropped\":%" PRIu64
           ",\"phase\":%d,\"keys\":%d,\"distance_q8\":%d,\"lateral_q8\":%d,"
           "\"speed_kmh\":%d,\"late\":%d,\"steer_q8\":%d}\n",
           s.lock_sha256, s.deadline_us, s.ticks, s.publications, picture, samples, sound,
           s.controls_reads, s.trace_dropped, (int)word(race,1), (int)word(race,4),
           (int)word(race,5), (int)word(race,6), (int)word(race,7),
           (int)word(race,22), (int)word(race,29));
    return 0;
#undef CHECK
}

static int join(char *out, size_t size, const char *folder, const char *leaf) {
    int n = snprintf(out, size, "%s/%s", folder, leaf);
    if (n >= 0 && (size_t)n < size) return 1;
    fprintf(stderr, "Package path too long\n");
    return 0;
}

int main(int argc, char **argv) {
    int frozen = argc > 2 && !strcmp(argv[argc-1], "--lock");
    if (frozen) --argc;
    if (argc < 2 || argc > 4 || !*argv[1]) {
        fprintf(stderr,"usage: nsfu-host PACKAGE [straight|left|right|idle] [300..10000 ms] [--lock]\n");
        return 2;
    }
    uint32_t drive = BH_BOARD_FORWARD, turn = 0;
    const char *mode = argc >= 3 ? argv[2] : "straight";
    if (!strcmp(mode, "left")) turn = BH_BOARD_LEFT;
    else if (!strcmp(mode, "right")) turn = BH_BOARD_RIGHT;
    else if (!strcmp(mode, "idle")) drive = 0;
    else if (strcmp(mode, "straight")) {
        fprintf(stderr, "Unknown driving mode\n");
        return 2;
    }
    unsigned long ms = 4500;
    if (argc == 4) {
        char *end;
        ms = strtoul(argv[3], &end, 10);
        if (*end || ms < 300 || ms > 10000) {
            fprintf(stderr, "Expected 300 to 10000 milliseconds of guest time\n");
            return 2;
        }
    }
    if (bh_board_api_version() != BH_BOARD_API_VERSION) {
        fprintf(stderr, "Incompatible BootHush board library\n");
        return 1;
    }
    char board[4096], images[4096], error[512] = {0};
    if (!join(board, sizeof board, argv[1], "nsfu.bhm") ||
        !join(images, sizeof images, argv[1], "nsfu.images.json")) return 2;
    if (frozen) {
        const char *locks[] = {"idea0002-full-v19.lock.json", "idea0002-full-v18.lock.json",
                               "idea0002-full-v17.lock.json"};
        for (size_t i = 0; i < sizeof locks / sizeof locks[0]; ++i) {
            if (!join(board, sizeof board, argv[1], locks[i])) return 2;
            FILE *file = fopen(board, "rb");
            if (file) { fclose(file); break; }
        }
    }
    bh_board *b = NULL;
    bh_board_result r = bh_board_open(board, images, &b, error, sizeof error);
    if (r != BH_BOARD_OK) {
        fprintf(stderr, "Board open failed (%d) %s\n", (int)r, error);
        return 1;
    }
    int result = session(b, drive, turn, ms);
    bh_board_close(b);
    return result;
}
