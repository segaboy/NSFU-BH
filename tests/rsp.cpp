// SPDX-License-Identifier: Apache-2.0
// A tiny test bus. The opcodes come from the two real v13 job generators.
#include "board_mips.h"
#include "board_rsp.h"
#include "jobs.h"
#include <algorithm>
#include <array>
#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "line %d: %s\n", __LINE__, #expr); return 1; } } while (0)

static int test(bool hold, unsigned period) {
    boothush::board::CpuMips cpu;
    boothush::board::CpuRsp sp;
    std::array<uint8_t, 4096> ram{}, im{}, dm{};
    if (hold) {
        std::copy_n(cpu1, sizeof(cpu1), ram.begin());
        std::copy_n(rsp1, sizeof(rsp1), im.begin());
    } else {
        std::copy_n(cpu0, sizeof(cpu0), ram.begin());
        std::copy_n(rsp0, sizeof(rsp0), im.begin());
    }
    const auto fetch = [](const auto &mem, uint32_t a) {
        return uint32_t(mem.at(a)) << 24 | uint32_t(mem.at(a+1)) << 16 |
               uint32_t(mem.at(a+2)) << 8 | uint32_t(mem.at(a+3));
    };
    sp.read32 = [&](uint32_t a) { return fetch(im, a); };
    sp.read8 = [&](uint32_t a) { return dm.at(a - 0x1000); };
    sp.write8 = [&](uint32_t a, uint8_t v) { dm.at(a - 0x1000) = v; };
    uint8_t request = 0, reply = 0;
    bool ready = false, corrupt = false;
    cpu.read32 = [&](uint32_t a) { return fetch(ram, a); };
    cpu.read8 = [&](uint32_t a) -> uint8_t {
        if (a == port) return request;
        if (a == 0x04040013) return uint8_t(sp.status());
        if (a == 0x04000f01) return dm[0xf01] ^ (corrupt ? 0xc0u : 0u);
        return ram.at(a);
    };
    cpu.write8 = [&](uint32_t a, uint8_t v) {
        if (a == port) { ready = true; reply = v; }
        else if (a == 0x04000f00) dm[0xf00] = v;
        else if (a == 0x04040013) sp.write_status(v);
        else ram.at(a) = v;
    };
    sp.reset();
    cpu.reset(0, 0, true);

    unsigned gap = 0, flash = 0, lamp = 0, tag = 0x40;
    auto send = [&](unsigned code) {
        request = uint8_t(tag | code);
        ready = false;
        for (unsigned i = 0; i < 512 && !ready; ++i) {
            CHECK(cpu.step());
            if (!(i % period)) CHECK(sp.step());
        }
        if (corrupt) {
            CHECK(!ready && sp.status() == 3);
            return 0;
        }
        if (code != 63) {
            if (!code || code > gap) flash = 0;
            else if (code < gap) flash = 7;
            else if (flash) --flash;
            lamp = code ? unsigned(std::max(0, 5 - int((code - 1)/8))) : 0;
            gap = code;
        }
        const unsigned sent = tag | (hold ? 0 : flash << 3);
        CHECK(ready && sp.status() == 3 && dm[0xf00] == request && dm[0xf01] == sent);
        CHECK(dm[0xf02] == flash && dm[0xf03] == gap);
        CHECK(reply == (sent | lamp));
        tag ^= 0xc0;
        return 0;
    };
    for (unsigned i : {0, 62, 61, 63, 63, 61, 61, 61, 61, 61, 61, 61, 61, 59, 0}) CHECK(!send(i));
    for (unsigned a = 0; a < 64; ++a)
        for (unsigned b = 0; b < 64; ++b) { CHECK(!send(a)); CHECK(!send(b)); }
    corrupt = true;
    CHECK(!send(34));
    return 0;
}

int main() {
    for (unsigned period : {1, 9}) for (bool held : {false, true}) CHECK(!test(held, period));
    return 0;
}
