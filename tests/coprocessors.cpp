// SPDX-License-Identifier: Apache-2.0
// Synthetic board links, real emitted guest opcodes. No retail input.
#include "board_jag_gpu.h"
#include "board_mips.h"
#include "Moira.h"
#include "firmware.h"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <memory>

using namespace boothush::board;

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "line %d: %s\n", __LINE__, #x); std::abort(); } } while (0)

static uint64_t playstation(bool held) {
    CpuMips cpu;
    std::array<uint8_t, 256> ram{};
    std::copy_n(held ? turn1 : turn0, sizeof(turn0), ram.begin());
    int request = 0, reply = -1, previous = 0;
    cpu.read32 = [&](uint32_t a) {
        return uint32_t(ram.at(a)) | uint32_t(ram.at(a+1)) << 8 |
               uint32_t(ram.at(a+2)) << 16 | uint32_t(ram.at(a+3)) << 24;
    };
    cpu.read8 = [&](uint32_t a) { CHECK(a == ps1_port); return uint8_t(request); };
    cpu.write8 = [&](uint32_t a, uint8_t v) {
        if (a == ps1_port) reply = v;
        else ram.at(a) = v;
    };
    cpu.reset(0, 0);
    cpu.gte_enabled = true;
    for (int i = 0; i <= 64; ++i) {
        const int code = i & 63, n = code-1, tag = i % 2 ? 128 : 64;
        request = tag | code;
        reply = -1;
        for (int j = 0; j < 150 && reply < 0; ++j) CHECK(cpu.step());
        const int lamp = held ? 0 : std::clamp(20*n, 0, 255) >> 6;
        const int result = code == 63 ? previous : (lamp << 4) | std::min(15, n*n >> 4);
        CHECK(reply == (tag | result) && ram[0xd0] == result && ram[0xd1] == request);
        previous = result;
    }
    CHECK(cpu.gte.commands == 62 && cpu.gte.cycles == 310);
    CHECK(cpu.gte.writes == 124 && cpu.gte.reads == 62);
    return cpu.cycles;
}

class Jaguar final : public moira::Moira {
    mutable JaguarGpu gpu;
    mutable std::array<uint8_t, 4096> local{};
    std::array<uint8_t, 1024> program{};
    uint8_t request = 0;
    mutable int reply = -1;
    bool stale = false;

    moira::u8 read8(moira::u32 a) const override {
        if (a == jag_port) return request;
        if (a >= JaguarGpu::local_base) return local.at(a-JaguarGpu::local_base);
        return program.at(a);
    }
    moira::u16 read16(moira::u32 a) const override {
        if (a >= 0xf02100 && a < 0xf02120) {
            uint32_t v;
            CHECK(gpu.read_control(a-0xf02100, 2, v));
            return uint16_t(v);
        }
        return uint16_t(read8(a) << 8 | read8(a+1));
    }
    moira::u32 read32(moira::u32 a) const override {
        return uint32_t(read16(a)) << 16 | read16(a+2);
    }
    void write8(moira::u32 a, moira::u8 v) const override {
        if (a == jag_port) reply = v;
        else local.at(a-JaguarGpu::local_base) = v;
    }
    void write16(moira::u32 a, moira::u16 v) const override {
        if (a >= 0xf02100 && a < 0xf02120) {
            CHECK(gpu.write_control(a-0xf02100, 2, v));
            return;
        }
        write8(a, uint8_t(v >> 8));
        write8(a+1, uint8_t(v));
    }
    void write32(moira::u32 a, moira::u32 v) const override {
        write16(a, uint16_t(v >> 16));
        write16(a+2, uint16_t(v));
    }

public:
    void test(bool held, int period) {
        std::copy_n(pace, sizeof(pace), program.begin());
        std::copy_n(held ? avoidance1 : avoidance0, sizeof(avoidance0), local.begin());
        gpu.read16 = [&](uint32_t a) { return read16(a); };
        gpu.read32 = [&](uint32_t a) { return read32(a); };
        gpu.write32 = [&](uint32_t a, uint32_t v) {
            write32(a, stale ? v ^ 0x00c00000u : v);
        };
        gpu.reset();
        setModel(moira::Model::M68000);
        reset();
        int previous = 0;
        for (int i = 0; i <= 65; ++i) {
            const int code = i & 63, n = code-1, tag = i % 2 ? 128 : 64;
            request = uint8_t(tag | code);
            reply = -1;
            stale = i == 65;
            for (int j = 0; j < 1024 && reply < 0; ++j) {
                execute();
                if (!(j % period)) CHECK(gpu.step());
            }
            CHECK(!gpu.running && gpu.starts == uint64_t(i+1) && gpu.halts == gpu.starts);
            CHECK(gpu.instructions == 36*gpu.starts && gpu.cycles == 46*gpu.starts);
            if (stale) {
                CHECK(reply < 0); // corrupt phase must not be forwarded to the bridge
                break;
            }
            const int shift = held ? 0 : code == 63 ? previous : std::min(7, (n*n+8) >> 4);
            const int speed = !code || code == 63 ? 0 : std::min(7, (n*n+12)/24);
            CHECK(reply == (tag | (shift << 3) | speed));
            CHECK(local[0xf00] == request && local[0xf01] == (tag | shift) && local[0xf02] == shift);
            previous = shift;
        }
    }
};

int main() {
    CHECK(playstation(true) == playstation(false));
    for (int period : {1, 9}) for (bool held : {false, true})
        std::make_unique<Jaguar>()->test(held, period);
    return 0;
}
