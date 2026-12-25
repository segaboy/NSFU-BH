# Full board wiring audit

Board `idea0002-full-v22` at `4b274cd683658d56634589592aac0e0f3cc742a952986799a9cfce6751e07b5b`.

**257 instances** include board helpers, memory banks and chip subfunctions. The ledger lists 257 instances with registered backends. 0 instances still need backends and 0 registered instances lack a known data path. Each instance still needs separate evidence of useful, consumed work in the running game.

Of 40 processor entries, 40 have backends and 39 have executable windows. GTE shares the R3000A's COP2 instruction path. Its GPF vector multiply has no private program. The little-endian ARM60 replaces the donor CPU under the same ID and counts once.

The Saturn and 32X secondaries each map the second 64 KiB of their own donor RAM. The last 256 bytes at physical offset `0x1ff00` are shared with the corresponding primary. The RSP has separate 4 KiB instruction and data banks. The VR4300 shares its data bank. The Jaguar GPU shares 4 KiB with the Jaguar 68000. Each producer controls its local worker through a register window. The other TOM functions and N64 graphics pipeline remain incomplete.

The ARM60 and ST018 share two 128 KiB 32X framebuffer banks at `0x09000000` and `0x09020000`. The control window at `0x09040000` accepts 16-bit transfers. The VDP selects a bank at frame publication and reads a 128×28 direct-color window through its line table. The custom bridge applies the color key, priority and 2× scaling for the 640×480 PVR2 output.

The same processors share the 512 KiB Saturn VDP1 command and texture bank at `0x0a000000` and 1 MiB of low work RAM at `0x0b000000`. The VDP1 registers at `0x0a080000` take 16-bit writes. The sprite engine renders into two internal 512x256 buffers and sends the front buffer to PVR2 at 1x scale.

Both ARM chips can reach the existing 8 MiB Dreamcast VRAM through a 32-bit aperture at `0x0d000000` and submit commands to the PowerVR2 tile accelerator at `0x10000000`. Board registers in the existing `0x08000000` window can also start list DMA from VRAM. The renderer writes a keyed RGB565 layer between the PS1 scene and Saturn sprites.

Three processors reach the 64 channels of the Dreamcast sound chip and its 2 MiB of sample memory: the ARM7 with registers at `0x00800000` and samples at `0x00000000`, the ARM60 with registers at `0x1b200000` and samples at `0x1b000000`, the SH-4 with registers at `0x00700000` and samples at `0x00800000`. It mixes in stereo. The ARM60 also reads a gamepad's stick and triggers at `0x0500000c`.

The R3000A reaches the motion decoder at `0x1f801820`, DMA channels 0 to 2 at `0x1f801080` and the PS1's GPU at `0x1f801810`. The decoder finishes 9,000 color squares a second. The ARM60 sees the PS1's main memory at `0x1c000000`, and the motors of a gamepad at `0x05000010`.

The lock declares 364 routes and 353 address windows. Counts include endpoints and intermediate bridges. A dependency alone establishes no data flow. The local-storage group comes from `CartridgeBus::stores` and the Genesis VDP reset bindings. See the runtime participation report for actual traffic. The last group shows one example per instance.

Regenerate with `python -B scripts/board_gaps.py --v22`. Add `--check` to test the checked-in table.

## Display and auxiliary processor paths

| Route | Producer | Destination | Protocol | Width (bits) |
| --- | --- | --- | --- | ---: |
| `route.v8_arm60_shared_vram` | `3do.cpu_arm60` | `dreamcast.vram_8m` | `arm60_shared_vram` | 32 |
| `route.v8_arm60_publish` | `3do.cpu_arm60` | `board.play_controls` | `arm60_publish` | 32 |
| `route.v9_st018_vram` | `snes.addon_st018` | `dreamcast.vram_8m` | `st018_vram` | 32 |
| `route.v10_snes_addon_st018_gp0_gp1` | `snes.addon_st018` | `ps1.gpu` | `ps1_gp0_gp1` | 32 |
| `route.v10_3do_cpu_arm60_gp0_gp1` | `3do.cpu_arm60` | `ps1.gpu` | `ps1_gp0_gp1` | 32 |
| `route.v10_ps1_vram` | `ps1.gpu` | `ps1.vram_1m` | `bgr555_1024x512` | 16 |
| `route.v11_3do_cpu_arm60_pvr2` | `3do.cpu_arm60` | `dreamcast.pvr2_clx2` | `pvr2_mmio` | 32 |
| `route.v11_snes_addon_st018_pvr2` | `snes.addon_st018` | `dreamcast.pvr2_clx2` | `pvr2_mmio` | 32 |
| `route.v11_pvr2_vram` | `dreamcast.pvr2_clx2` | `dreamcast.vram_8m` | `rgb565_640x480` | 64 |
| `route.v11_ps1_overlay` | `ps1.gpu` | `dreamcast.pvr2_clx2` | `bgr555_640x480_keyed` | 16 |
| `route.v11_pvr2_display` | `dreamcast.pvr2_clx2` | `board.play_controls` | `rgb565_640x480` | 16 |
| `route.v12_saturn_sh2_master_ram` | `saturn.cpu_sh2_master` | `saturn.work_ram_high_1m` | `sh2_shared_ram` | 32 |
| `route.v12_saturn_sh2_slave_ram` | `saturn.cpu_sh2_slave` | `saturn.work_ram_high_1m` | `sh2_shared_ram` | 32 |
| `route.v12_sega32x_sh2_master_ram` | `sega32x.cpu_sh2_master` | `sega32x.sdram_256k` | `sh2_shared_ram` | 32 |
| `route.v12_sega32x_sh2_slave_ram` | `sega32x.cpu_sh2_slave` | `sega32x.sdram_256k` | `sh2_shared_ram` | 32 |
| `route.ps1_gte_cop2` | `ps1.cpu_r3000a` | `ps1.gte_cop2` | `mips_cop2` | 32 |
| `route.v13_rsp_fetch` | `n64.rsp` | `n64.rsp_imem_4k` | `rsp_fetch` | 32 |
| `route.v13_rsp_data` | `n64.rsp` | `n64.rsp_dmem_4k` | `rsp_data` | 32 |
| `route.v13_vr4300_sp_dmem` | `n64.cpu_vr4300` | `n64.rsp_dmem_4k` | `vr4300_sp_dmem` | 32 |
| `route.v13_vr4300_sp_status` | `n64.cpu_vr4300` | `n64.rsp` | `vr4300_sp_status` | 32 |
| `route.v13_tom_gpu_local` | `jaguar.tom_gpu` | `jaguar.tom_local_ram_4k` | `tom_gpu_local` | 32 |
| `route.v13_jaguar_m68k_gpu_ram` | `jaguar.cpu_m68000` | `jaguar.tom_local_ram_4k` | `jaguar_m68k_gpu_ram` | 16 |
| `route.v13_jaguar_gpu_control` | `jaguar.cpu_m68000` | `jaguar.tom_gpu` | `jaguar_gpu_control` | 16 |
| `route.v14_3do_cpu_arm60_fb0` | `3do.cpu_arm60` | `sega32x.fb_dram_0_128k` | `sega32x_le_words` | 32 |
| `route.v14_3do_cpu_arm60_fb1` | `3do.cpu_arm60` | `sega32x.fb_dram_1_128k` | `sega32x_le_words` | 32 |
| `route.v14_3do_cpu_arm60_vdp` | `3do.cpu_arm60` | `sega32x.vdp_315_5781` | `sega32x_vdp_mmio` | 16 |
| `route.v14_snes_addon_st018_fb0` | `snes.addon_st018` | `sega32x.fb_dram_0_128k` | `sega32x_le_words` | 32 |
| `route.v14_snes_addon_st018_fb1` | `snes.addon_st018` | `sega32x.fb_dram_1_128k` | `sega32x_le_words` | 32 |
| `route.v14_snes_addon_st018_vdp` | `snes.addon_st018` | `sega32x.vdp_315_5781` | `sega32x_vdp_mmio` | 16 |
| `route.v14_vdp_fb0` | `sega32x.vdp_315_5781` | `sega32x.fb_dram_0_128k` | `sega32x_direct_words` | 16 |
| `route.v14_vdp_fb1` | `sega32x.vdp_315_5781` | `sega32x.fb_dram_1_128k` | `sega32x_direct_words` | 16 |
| `route.v14_sega32x_overlay` | `sega32x.vdp_315_5781` | `dreamcast.pvr2_clx2` | `sega32x_bgr555_overlay` | 16 |
| `route.v15_3do_cpu_arm60_vram` | `3do.cpu_arm60` | `saturn.vdp1_vram_512k` | `saturn_vdp1_le_words` | 32 |
| `route.v15_3do_cpu_arm60_vdp1` | `3do.cpu_arm60` | `saturn.vdp1` | `saturn_vdp1_mmio` | 16 |
| `route.v15_3do_cpu_arm60_low` | `3do.cpu_arm60` | `saturn.work_ram_low_1m` | `saturn_low_le` | 32 |
| `route.v15_snes_addon_st018_vram` | `snes.addon_st018` | `saturn.vdp1_vram_512k` | `saturn_vdp1_le_words` | 32 |
| `route.v15_snes_addon_st018_vdp1` | `snes.addon_st018` | `saturn.vdp1` | `saturn_vdp1_mmio` | 16 |
| `route.v15_snes_addon_st018_low` | `snes.addon_st018` | `saturn.work_ram_low_1m` | `saturn_low_le` | 32 |
| `route.v15_vdp1_vram` | `saturn.vdp1` | `saturn.vdp1_vram_512k` | `saturn_vdp1_words` | 16 |
| `route.v15_vdp1_overlay` | `saturn.vdp1` | `dreamcast.pvr2_clx2` | `saturn_vdp1_bgr555_overlay` | 16 |
| `route.v16_3do_cpu_arm60_vram` | `3do.cpu_arm60` | `dreamcast.vram_8m` | `pvr2_vram32` | 32 |
| `route.v16_3do_cpu_arm60_fifo` | `3do.cpu_arm60` | `dreamcast.pvr2_clx2` | `pvr2_ta_fifo` | 32 |
| `route.v16_snes_addon_st018_vram` | `snes.addon_st018` | `dreamcast.vram_8m` | `pvr2_vram32` | 32 |
| `route.v16_snes_addon_st018_fifo` | `snes.addon_st018` | `dreamcast.pvr2_clx2` | `pvr2_ta_fifo` | 32 |
| `route.v16_pvr2_render` | `dreamcast.pvr2_clx2` | `dreamcast.vram_8m` | `pvr2_ta_render` | 64 |
| `route.v16_pvr2_list` | `dreamcast.vram_8m` | `dreamcast.pvr2_clx2` | `pvr2_ta_list_dma` | 64 |
| `route.v17_3do_cpu_arm60_vram` | `3do.cpu_arm60` | `saturn.vdp2_vram_512k` | `saturn_vdp2_le_words` | 32 |
| `route.v17_3do_cpu_arm60_vdp2` | `3do.cpu_arm60` | `saturn.vdp2` | `saturn_vdp2_mmio` | 16 |
| `route.v17_snes_addon_st018_vram` | `snes.addon_st018` | `saturn.vdp2_vram_512k` | `saturn_vdp2_le_words` | 32 |
| `route.v17_snes_addon_st018_vdp2` | `snes.addon_st018` | `saturn.vdp2` | `saturn_vdp2_mmio` | 16 |
| `route.v17_vdp2_vram` | `saturn.vdp2` | `saturn.vdp2_vram_512k` | `saturn_vdp2_words` | 16 |
| `route.v17_vdp2_layer` | `saturn.vdp2` | `dreamcast.pvr2_clx2` | `saturn_vdp2_bgr555_background` | 16 |
| `route.v18.3do.madam.3do.vram_1m` | `3do.madam` | `3do.vram_1m` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.3do.madam` | `3do.cpu_arm60` | `3do.madam` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.3do.madam` | `snes.addon_st018` | `3do.madam` | `raster_le32` | 32 |
| `route.v18.atari5200.antic.atari5200.ram_16k` | `atari5200.antic` | `atari5200.ram_16k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.atari5200.antic` | `3do.cpu_arm60` | `atari5200.antic` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.atari5200.antic` | `snes.addon_st018` | `atari5200.antic` | `raster_le32` | 32 |
| `route.v18.atari5200.gtia.atari5200.ram_16k` | `atari5200.gtia` | `atari5200.ram_16k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.atari5200.gtia` | `3do.cpu_arm60` | `atari5200.gtia` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.atari5200.gtia` | `snes.addon_st018` | `atari5200.gtia` | `raster_le32` | 32 |
| `route.v18.atari7800.maria.atari7800.sram_4k` | `atari7800.maria` | `atari7800.sram_4k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.atari7800.maria` | `3do.cpu_arm60` | `atari7800.maria` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.atari7800.maria` | `snes.addon_st018` | `atari7800.maria` | `raster_le32` | 32 |
| `route.v18.colecovision.vdp_tms9928a.colecovision.vram_16k` | `colecovision.vdp_tms9928a` | `colecovision.vram_16k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.colecovision.vdp_tms9928a` | `3do.cpu_arm60` | `colecovision.vdp_tms9928a` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.colecovision.vdp_tms9928a` | `snes.addon_st018` | `colecovision.vdp_tms9928a` | `raster_le32` | 32 |
| `route.v18.gameboy.ppu_dmg.gameboy.vram_8k` | `gameboy.ppu_dmg` | `gameboy.vram_8k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.gameboy.ppu_dmg` | `3do.cpu_arm60` | `gameboy.ppu_dmg` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.gameboy.ppu_dmg` | `snes.addon_st018` | `gameboy.ppu_dmg` | `raster_le32` | 32 |
| `route.v18.gamegear.vdp_lcd.gamegear.vram_16k` | `gamegear.vdp_lcd` | `gamegear.vram_16k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.gamegear.vdp_lcd` | `3do.cpu_arm60` | `gamegear.vdp_lcd` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.gamegear.vdp_lcd` | `snes.addon_st018` | `gamegear.vdp_lcd` | `raster_le32` | 32 |
| `route.v18.gbc.ppu_cgb.gbc.vram_16k` | `gbc.ppu_cgb` | `gbc.vram_16k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.gbc.ppu_cgb` | `3do.cpu_arm60` | `gbc.ppu_cgb` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.gbc.ppu_cgb` | `snes.addon_st018` | `gbc.ppu_cgb` | `raster_le32` | 32 |
| `route.v18.intellivision.stic_8900.intellivision.gram_512b` | `intellivision.stic_8900` | `intellivision.gram_512b` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.intellivision.stic_8900` | `3do.cpu_arm60` | `intellivision.stic_8900` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.intellivision.stic_8900` | `snes.addon_st018` | `intellivision.stic_8900` | `raster_le32` | 32 |
| `route.v18.jaguar.tom_asic.jaguar.dram_2m` | `jaguar.tom_asic` | `jaguar.dram_2m` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.jaguar.tom_asic` | `3do.cpu_arm60` | `jaguar.tom_asic` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.jaguar.tom_asic` | `snes.addon_st018` | `jaguar.tom_asic` | `raster_le32` | 32 |
| `route.v18.lynx.suzy_blitter.lynx.dram_64k` | `lynx.suzy_blitter` | `lynx.dram_64k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.lynx.suzy_blitter` | `3do.cpu_arm60` | `lynx.suzy_blitter` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.lynx.suzy_blitter` | `snes.addon_st018` | `lynx.suzy_blitter` | `raster_le32` | 32 |
| `route.v18.n64.rdp.n64.rdram_4m` | `n64.rdp` | `n64.rdram_4m` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.n64.rdp` | `3do.cpu_arm60` | `n64.rdp` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.n64.rdp` | `snes.addon_st018` | `n64.rdp` | `raster_le32` | 32 |
| `route.v18.n64.vi.n64.rdram_4m` | `n64.vi` | `n64.rdram_4m` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.n64.vi` | `3do.cpu_arm60` | `n64.vi` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.n64.vi` | `snes.addon_st018` | `n64.vi` | `raster_le32` | 32 |
| `route.v18.neogeo.lspc2_video.neogeo.vram_68k` | `neogeo.lspc2_video` | `neogeo.vram_68k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.neogeo.lspc2_video` | `3do.cpu_arm60` | `neogeo.lspc2_video` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.neogeo.lspc2_video` | `snes.addon_st018` | `neogeo.lspc2_video` | `raster_le32` | 32 |
| `route.v18.nes.ppu_2c02.nes.vram_2k` | `nes.ppu_2c02` | `nes.vram_2k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.nes.ppu_2c02` | `3do.cpu_arm60` | `nes.ppu_2c02` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.nes.ppu_2c02` | `snes.addon_st018` | `nes.ppu_2c02` | `raster_le32` | 32 |
| `route.v18.ngpc.k2ge_video.ngpc.vram_16k` | `ngpc.k2ge_video` | `ngpc.vram_16k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.ngpc.k2ge_video` | `3do.cpu_arm60` | `ngpc.k2ge_video` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.ngpc.k2ge_video` | `snes.addon_st018` | `ngpc.k2ge_video` | `raster_le32` | 32 |
| `route.v18.odyssey2.vdc_8244.odyssey2.ram_ext_128b` | `odyssey2.vdc_8244` | `odyssey2.ram_ext_128b` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.odyssey2.vdc_8244` | `3do.cpu_arm60` | `odyssey2.vdc_8244` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.odyssey2.vdc_8244` | `snes.addon_st018` | `odyssey2.vdc_8244` | `raster_le32` | 32 |
| `route.v18.pce.vce_huc6260.pce.vram_64k` | `pce.vce_huc6260` | `pce.vram_64k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.pce.vce_huc6260` | `3do.cpu_arm60` | `pce.vce_huc6260` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.pce.vce_huc6260` | `snes.addon_st018` | `pce.vce_huc6260` | `raster_le32` | 32 |
| `route.v18.pce.vdc_huc6270.pce.vram_64k` | `pce.vdc_huc6270` | `pce.vram_64k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.pce.vdc_huc6270` | `3do.cpu_arm60` | `pce.vdc_huc6270` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.pce.vdc_huc6270` | `snes.addon_st018` | `pce.vdc_huc6270` | `raster_le32` | 32 |
| `route.v18.saturn.scu.saturn.work_ram_high_1m` | `saturn.scu` | `saturn.work_ram_high_1m` | `raster_local` | 32 |
| `route.v18.saturn.scu.saturn.vdp1_vram_512k` | `saturn.scu` | `saturn.vdp1_vram_512k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.saturn.scu` | `3do.cpu_arm60` | `saturn.scu` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.saturn.scu` | `snes.addon_st018` | `saturn.scu` | `raster_le32` | 32 |
| `route.v18.segacd.asic_315_5548.segacd.word_ram_256k` | `segacd.asic_315_5548` | `segacd.word_ram_256k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.segacd.asic_315_5548` | `3do.cpu_arm60` | `segacd.asic_315_5548` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.segacd.asic_315_5548` | `snes.addon_st018` | `segacd.asic_315_5548` | `raster_le32` | 32 |
| `route.v18.sms.vdp_315_5124.sms.vram_16k` | `sms.vdp_315_5124` | `sms.vram_16k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.sms.vdp_315_5124` | `3do.cpu_arm60` | `sms.vdp_315_5124` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.sms.vdp_315_5124` | `snes.addon_st018` | `sms.vdp_315_5124` | `raster_le32` | 32 |
| `route.v18.snes.ppu1_5c77.snes.vram_64k` | `snes.ppu1_5c77` | `snes.vram_64k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.snes.ppu1_5c77` | `3do.cpu_arm60` | `snes.ppu1_5c77` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.snes.ppu1_5c77` | `snes.addon_st018` | `snes.ppu1_5c77` | `raster_le32` | 32 |
| `route.v18.snes.ppu2_5c78.snes.vram_64k` | `snes.ppu2_5c78` | `snes.vram_64k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.snes.ppu2_5c78` | `3do.cpu_arm60` | `snes.ppu2_5c78` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.snes.ppu2_5c78` | `snes.addon_st018` | `snes.ppu2_5c78` | `raster_le32` | 32 |
| `route.v18.wsc.sphinx_video.wsc.sram_64k` | `wsc.sphinx_video` | `wsc.sram_64k` | `raster_local` | 32 |
| `route.v18.3do.cpu_arm60.wsc.sphinx_video` | `3do.cpu_arm60` | `wsc.sphinx_video` | `raster_le32` | 32 |
| `route.v18.snes.addon_st018.wsc.sphinx_video` | `snes.addon_st018` | `wsc.sphinx_video` | `raster_le32` | 32 |
| `route.v19.3do.cpu_arm60.gameboy.addon_mbc3` | `3do.cpu_arm60` | `gameboy.addon_mbc3` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.gameboy.addon_mbc7` | `3do.cpu_arm60` | `gameboy.addon_mbc7` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.nes.addon_mmc3` | `3do.cpu_arm60` | `nes.addon_mmc3` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.snes.addon_obc1` | `3do.cpu_arm60` | `snes.addon_obc1` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.snes.addon_dsp2` | `3do.cpu_arm60` | `snes.addon_dsp2` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.snes.addon_srtc` | `3do.cpu_arm60` | `snes.addon_srtc` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.snes.addon_sdd1` | `3do.cpu_arm60` | `snes.addon_sdd1` | `aux19_mmio` | 32 |
| `route.v19.3do.cpu_arm60.genesis.vdp_315_5313` | `3do.cpu_arm60` | `genesis.vdp_315_5313` | `aux19_mmio` | 32 |
| `route.v19.3do.cpu_arm60.atari2600.tia_co10444` | `3do.cpu_arm60` | `atari2600.tia_co10444` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.atari2600.riot_6532` | `3do.cpu_arm60` | `atari2600.riot_6532` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.atari2600.addon_sara_ram_128b` | `3do.cpu_arm60` | `atari2600.addon_sara_ram_128b` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.atari2600.cbs_ram_plus_256b` | `3do.cpu_arm60` | `atari2600.cbs_ram_plus_256b` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.atari2600.starpath_ram_6k` | `3do.cpu_arm60` | `atari2600.starpath_ram_6k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.colecovision.adam_ram_64k` | `3do.cpu_arm60` | `colecovision.adam_ram_64k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.genesis.svp_dram_128k` | `3do.cpu_arm60` | `genesis.svp_dram_128k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.intellivision.ecs_ram_2k` | `3do.cpu_arm60` | `intellivision.ecs_ram_2k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.jaguar.jerry_local_ram_8k` | `3do.cpu_arm60` | `jaguar.jerry_local_ram_8k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.n64.addon_expansion_rdram_4m` | `3do.cpu_arm60` | `n64.addon_expansion_rdram_4m` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.nes.fds_chr_ram_8k` | `3do.cpu_arm60` | `nes.fds_chr_ram_8k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.nes.fds_prg_ram_32k` | `3do.cpu_arm60` | `nes.fds_prg_ram_32k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.nes.mmc5_exram_1k` | `3do.cpu_arm60` | `nes.mmc5_exram_1k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.pce.addon_arcade_ram_2m` | `3do.cpu_arm60` | `pce.addon_arcade_ram_2m` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.pce.cd_work_ram_64k` | `3do.cpu_arm60` | `pce.cd_work_ram_64k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.pce.super_system_ram_192k` | `3do.cpu_arm60` | `pce.super_system_ram_192k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.ps1.pocketstation_sram_2k` | `3do.cpu_arm60` | `ps1.pocketstation_sram_2k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.ps1.spu_ram_512k` | `3do.cpu_arm60` | `ps1.spu_ram_512k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.saturn.addon_backup_512k` | `3do.cpu_arm60` | `saturn.addon_backup_512k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.saturn.addon_ram_cart_1m` | `3do.cpu_arm60` | `saturn.addon_ram_cart_1m` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.saturn.addon_ram_cart_4m` | `3do.cpu_arm60` | `saturn.addon_ram_cart_4m` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.segacd.pcm_ram_64k` | `3do.cpu_arm60` | `segacd.pcm_ram_64k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.snes.bs_psram_512k` | `3do.cpu_arm60` | `snes.bs_psram_512k` | `aux19_mmio` | 8 |
| `route.v19.3do.cpu_arm60.snes.bs_sram_32k` | `3do.cpu_arm60` | `snes.bs_sram_32k` | `aux19_mmio` | 8 |
| `route.v20.3do.cpu_arm60.board.media_drive` | `3do.cpu_arm60` | `board.media_drive` | `media20_mmio` | 32 |
| `route.v20.board.media_drive.3do.dram_2m` | `board.media_drive` | `3do.dram_2m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.3do.vram_1m` | `board.media_drive` | `3do.vram_1m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.dreamcast.main_ram_16m` | `board.media_drive` | `dreamcast.main_ram_16m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.dreamcast.vram_8m` | `board.media_drive` | `dreamcast.vram_8m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.dreamcast.audio_ram_2m` | `board.media_drive` | `dreamcast.audio_ram_2m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.ps1.main_ram_2m` | `board.media_drive` | `ps1.main_ram_2m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.ps1.vram_1m` | `board.media_drive` | `ps1.vram_1m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.ps1.spu_ram_512k` | `board.media_drive` | `ps1.spu_ram_512k` | `media20_dma` | 32 |
| `route.v20.board.media_drive.saturn.work_ram_low_1m` | `board.media_drive` | `saturn.work_ram_low_1m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.saturn.work_ram_high_1m` | `board.media_drive` | `saturn.work_ram_high_1m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.saturn.vdp1_vram_512k` | `board.media_drive` | `saturn.vdp1_vram_512k` | `media20_dma` | 32 |
| `route.v20.board.media_drive.saturn.vdp2_vram_512k` | `board.media_drive` | `saturn.vdp2_vram_512k` | `media20_dma` | 32 |
| `route.v20.board.media_drive.saturn.addon_ram_cart_4m` | `board.media_drive` | `saturn.addon_ram_cart_4m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.n64.rdram_4m` | `board.media_drive` | `n64.rdram_4m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.n64.addon_expansion_rdram_4m` | `board.media_drive` | `n64.addon_expansion_rdram_4m` | `media20_dma` | 32 |
| `route.v20.board.media_drive.jaguar.dram_2m` | `board.media_drive` | `jaguar.dram_2m` | `media20_dma` | 32 |
| `route.v21.dreamcast.aica_arm7.dreamcast.aica_dsp` | `dreamcast.aica_arm7` | `dreamcast.aica_dsp` | `aica21_mmio` | 32 |
| `route.v21.3do.cpu_arm60.dreamcast.aica_dsp` | `3do.cpu_arm60` | `dreamcast.aica_dsp` | `aica21_mmio` | 32 |
| `route.v21.3do.cpu_arm60.dreamcast.audio_ram_2m` | `3do.cpu_arm60` | `dreamcast.audio_ram_2m` | `aica21_ram` | 32 |
| `route.v21.dreamcast.cpu_sh4.dreamcast.aica_dsp` | `dreamcast.cpu_sh4` | `dreamcast.aica_dsp` | `aica21_mmio` | 32 |
| `route.v21.dreamcast.cpu_sh4.dreamcast.audio_ram_2m` | `dreamcast.cpu_sh4` | `dreamcast.audio_ram_2m` | `aica21_ram` | 32 |
| `route.v21.dreamcast.aica_dsp.dreamcast.audio_ram_2m` | `dreamcast.aica_dsp` | `dreamcast.audio_ram_2m` | `aica21_samples` | 32 |
| `route.v21.dreamcast.aica_dsp.board.audio_mixer` | `dreamcast.aica_dsp` | `board.audio_mixer` | `pcm_44k1_stereo` | 32 |
| `route.v22.ps1.cpu_r3000a.ps1.mdec` | `ps1.cpu_r3000a` | `ps1.mdec` | `ps1_mdec_mmio` | 32 |
| `route.v22.ps1.cpu_r3000a.ps1.dma` | `ps1.cpu_r3000a` | `ps1.dma` | `ps1_dma_mmio` | 32 |
| `route.v22.ps1.cpu_r3000a.ps1.gpu` | `ps1.cpu_r3000a` | `ps1.gpu` | `ps1_gp0_gp1` | 32 |
| `route.v22.ps1.dma.ps1.main_ram_2m` | `ps1.dma` | `ps1.main_ram_2m` | `ps1_dma_blocks` | 32 |
| `route.v22.ps1.dma.ps1.mdec` | `ps1.dma` | `ps1.mdec` | `ps1_dma_request` | 32 |
| `route.v22.ps1.dma.ps1.gpu` | `ps1.dma` | `ps1.gpu` | `ps1_dma_request` | 32 |
| `route.v22.3do.cpu_arm60.ps1.main_ram_2m` | `3do.cpu_arm60` | `ps1.main_ram_2m` | `arm60_ps1_ram` | 32 |
| `route.v22.ps1.gpu.dreamcast.pvr2_clx2` | `ps1.gpu` | `dreamcast.pvr2_clx2` | `rgb888_320x240_opaque` | 16 |

## Backend missing (0)

| Instance | Role | Backend | Routes | Windows | Required companions or dependents |
| --- | --- | --- | ---: | ---: | --- |

## Registered without a known path (0)

| Instance | Role | Backend | Routes | Windows | Required companions or dependents |
| --- | --- | --- | ---: | ---: | --- |

## Device-local storage bindings (11)

| Instance | Role | Backend | Routes | Windows | Owner |
| --- | --- | --- | ---: | ---: | --- |
| `board.mbc7_tilt_input` | rom | `memory_rom` | 0 | 0 | `gameboy.addon_mbc7` |
| `gameboy.mbc3_ram_32k` | memory | `memory_bank` | 0 | 0 | `gameboy.addon_mbc3` |
| `gameboy.mbc3_rom_128k` | rom | `memory_rom` | 0 | 0 | `gameboy.addon_mbc3` |
| `gameboy.mbc7_eeprom_256b` | memory | `memory_bank` | 0 | 0 | `gameboy.addon_mbc7` |
| `gameboy.mbc7_rom_1m` | rom | `memory_rom` | 0 | 0 | `gameboy.addon_mbc7` |
| `genesis.cram_128b` | vram | `memory_bank` | 0 | 0 | `genesis.vdp_315_5313` |
| `genesis.vram_64k` | vram | `memory_bank` | 0 | 0 | `genesis.vdp_315_5313` |
| `nes.mmc3_chr_rom_128k` | rom | `memory_rom` | 0 | 0 | `nes.addon_mmc3` |
| `nes.mmc3_prg_ram_8k` | memory | `memory_bank` | 0 | 0 | `nes.addon_mmc3` |
| `nes.mmc3_prg_rom_256k` | rom | `memory_rom` | 0 | 0 | `nes.addon_mmc3` |
| `snes.obc1_ram_8k` | memory | `memory_bank` | 0 | 0 | `snes.addon_obc1` |

## Explicit route or address map (246)

| Instance | Role | Backend | Routes | Windows | Route or window |
| --- | --- | --- | ---: | ---: | --- |
| `3do.clio_dspp` | audio_dsp | `console_dsp_audio` | 3 | 2 | `route.3do_cpu_arm60_to_audio` |
| `3do.cpu_arm60` | cpu | `cpu_arm32` | 79 | 83 | `route.bridge_m68k_to_3do` |
| `3do.dram_2m` | memory | `memory_bank` | 2 | 2 | `route.v9_st018_dram` |
| `3do.madam` | gpu | `raster_3do_madam` | 3 | 2 | `route.v18.3do.madam.3do.vram_1m` |
| `3do.vram_1m` | vram | `memory_bank` | 2 | 0 | `route.v18.3do.madam.3do.vram_1m` |
| `atari2600.addon_dpc` | audio | `addon_dpc` | 2 | 2 | `route.atari2600_addon_dpc_to_mixer` |
| `atari2600.addon_sara_ram_128b` | memory | `memory_bank` | 1 | 2 | `route.v19.3do.cpu_arm60.atari2600.addon_sara_ram_128b` |
| `atari2600.boot_rom_4k` | rom | `memory_rom` | 0 | 1 | `atari2600.cpu_6507` at `0x00001000` |
| `atari2600.cbs_ram_plus_256b` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_5b0000` |
| `atari2600.cpu_6507` | cpu | `cpu_6507` | 1 | 8 | `route.2600_input_to_m68k` |
| `atari2600.riot_6532` | io | `atari2600_riot` | 1 | 2 | `route.v19.3do.cpu_arm60.atari2600.riot_6532` |
| `atari2600.riot_ram_128b` | memory | `memory_bank` | 0 | 2 | `atari2600.cpu_6507` at `0x00000080` |
| `atari2600.starpath_ram_6k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_5c0000` |
| `atari2600.tia_audio` | audio | `atari2600_tia_audio` | 2 | 1 | `route.tia_audio_to_mixer` |
| `atari2600.tia_co10444` | video | `atari2600_tia_video` | 2 | 2 | `route.tia_to_compositor` |
| `atari5200.antic` | video | `raster_atari5200_antic` | 3 | 2 | `route.v18.atari5200.antic.atari5200.ram_16k` |
| `atari5200.cpu_6502c` | cpu | `cpu_6502` | 2 | 3 | `route.bridge_m68k_to_5200` |
| `atari5200.gtia` | video | `raster_atari5200_gtia` | 3 | 2 | `route.v18.atari5200.gtia.atari5200.ram_16k` |
| `atari5200.pokey` | audio | `atari_pokey` | 3 | 2 | `route.atari5200_to_audio` |
| `atari5200.ram_16k` | memory | `memory_bank` | 2 | 1 | `route.v18.atari5200.antic.atari5200.ram_16k` |
| `atari7800.addon_pokey` | audio | `atari_pokey` | 3 | 2 | `route.v6_atari7800_cpu_6502c_004000` |
| `atari7800.cpu_6502c` | cpu | `cpu_6502` | 3 | 4 | `route.bridge_m68k_to_7800` |
| `atari7800.maria` | video | `raster_atari7800_maria` | 3 | 2 | `route.v18.atari7800.maria.atari7800.sram_4k` |
| `atari7800.sram_4k` | memory | `memory_bank` | 1 | 1 | `route.v18.atari7800.maria.atari7800.sram_4k` |
| `atari7800.tia_audio` | audio | `atari2600_tia_audio` | 3 | 2 | `route.atari7800_cpu_6502c_to_audio` |
| `board.addr_decoder_m68k` | decoder | `helper_decoder` | 2 | 98 | `route.m68k_to_vdp` |
| `board.audio_mixer` | audio_mixer | `helper_mixer` | 36 | 0 | `route.sdsp_to_mixer` |
| `board.bank_sel_m68k_xfer` | helper | `helper_bank_selector` | 0 | 2 | `genesis.cpu_m68000` at `0x00200000` |
| `board.bridge_2600_to_m68k` | bridge | `helper_latch` | 1 | 2 | `route.2600_input_to_m68k` |
| `board.bridge_m68k_to_32x` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_32x` |
| `board.bridge_m68k_to_3do` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_3do` |
| `board.bridge_m68k_to_5200` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_5200` |
| `board.bridge_m68k_to_7800` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_7800` |
| `board.bridge_m68k_to_aica` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_aica` |
| `board.bridge_m68k_to_coleco` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_coleco` |
| `board.bridge_m68k_to_gb` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_gb` |
| `board.bridge_m68k_to_gbc` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_gbc` |
| `board.bridge_m68k_to_gg` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_gg` |
| `board.bridge_m68k_to_intv` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_intv` |
| `board.bridge_m68k_to_jaguar` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_jaguar` |
| `board.bridge_m68k_to_lynx` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_lynx` |
| `board.bridge_m68k_to_n64` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_n64` |
| `board.bridge_m68k_to_neogeo` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_neogeo` |
| `board.bridge_m68k_to_neogeo_z80a` | bridge | `helper_mailbox` | 2 | 2 | `route.v7_neogeo_z80a_command` |
| `board.bridge_m68k_to_nes` | bridge | `helper_mailbox` | 1 | 2 | `route.m68k_to_nes` |
| `board.bridge_m68k_to_ngpc` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_ngpc` |
| `board.bridge_m68k_to_ngpc_z80a` | bridge | `helper_mailbox` | 2 | 2 | `route.v7_ngpc_z80a_command` |
| `board.bridge_m68k_to_o2` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_o2` |
| `board.bridge_m68k_to_pce` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_pce` |
| `board.bridge_m68k_to_ps1` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_ps1` |
| `board.bridge_m68k_to_sa1` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_sa1` |
| `board.bridge_m68k_to_sat68k` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_sat68k` |
| `board.bridge_m68k_to_saturn` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_saturn` |
| `board.bridge_m68k_to_segacd` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_segacd` |
| `board.bridge_m68k_to_sms` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_sms` |
| `board.bridge_m68k_to_snes5a22` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_snes5a22` |
| `board.bridge_m68k_to_spc700` | bridge | `helper_bridge` | 1 | 1 | `route.m68k_to_spc700` |
| `board.bridge_m68k_to_st018` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_st018` |
| `board.bridge_m68k_to_superfx` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_superfx` |
| `board.bridge_m68k_to_wsc` | bridge | `helper_mailbox` | 1 | 2 | `route.bridge_m68k_to_wsc` |
| `board.bridge_m68k_to_z80` | bridge | `helper_mailbox` | 1 | 2 | `route.m68k_to_z80` |
| `board.display_compositor` | display_compositor | `helper_compositor` | 3 | 0 | `route.vdp_to_compositor` |
| `board.media_drive` | bridge | `media_drive` | 17 | 1 | `route.v20.3do.cpu_arm60.board.media_drive` |
| `board.play_controls` | bridge | `helper_bridge` | 4 | 5 | `route.v8_arm60_play_input` |
| `board.sh4_reset_ctrl` | helper | `helper_reset_ctrl` | 1 | 1 | `route.m68k_to_sh4_reset` |
| `colecovision.adam_ram_64k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_5e0000` |
| `colecovision.cpu_z80a` | cpu | `cpu_z80` | 2 | 3 | `route.bridge_m68k_to_coleco` |
| `colecovision.psg_sn76489` | audio | `genesis_psg_sn76489` | 3 | 2 | `route.colecovision_cpu_z80a_to_audio` |
| `colecovision.ram_1k` | memory | `memory_bank` | 0 | 1 | `colecovision.cpu_z80a` at `0x00000000` |
| `colecovision.vdp_tms9928a` | video | `raster_colecovision_vdp_tms9928a` | 3 | 2 | `route.v18.colecovision.vdp_tms9928a.colecovision.vram_16k` |
| `colecovision.vram_16k` | vram | `memory_bank` | 1 | 0 | `route.v18.colecovision.vdp_tms9928a.colecovision.vram_16k` |
| `dreamcast.aica_arm7` | audio_cpu | `cpu_arm32` | 2 | 4 | `route.bridge_m68k_to_aica` |
| `dreamcast.aica_dsp` | audio_dsp | `aica_sampler` | 5 | 6 | `route.v21.dreamcast.aica_arm7.dreamcast.aica_dsp` |
| `dreamcast.audio_ram_2m` | sound_ram | `memory_bank` | 4 | 3 | `route.v20.board.media_drive.dreamcast.audio_ram_2m` |
| `dreamcast.cpu_sh4` | cpu | `sh4_core` | 4 | 6 | `route.m68k_to_sh4_reset` |
| `dreamcast.main_ram_16m` | memory | `memory_bank` | 2 | 3 | `route.v9_st018_scratch` |
| `dreamcast.pvr2_clx2` | gpu | `pvr2_ta` | 13 | 4 | `route.v11_3do_cpu_arm60_pvr2` |
| `dreamcast.tmu0` | io | `helper_mailbox` | 1 | 2 | `route.v6_genesis_cpu_m68000_442020` |
| `dreamcast.vram_8m` | vram | `memory_bank` | 8 | 5 | `route.v8_arm60_shared_vram` |
| `gameboy.addon_mbc3` | cartridge | `addon_mbc3` | 3 | 3 | `route.v6_gameboy_cpu_lr35902_000000` |
| `gameboy.addon_mbc7` | cartridge | `addon_mbc7` | 2 | 2 | `route.v6_genesis_cpu_m68000_470000` |
| `gameboy.apu_dmg` | audio | `gb_apu` | 3 | 2 | `route.gameboy_to_audio` |
| `gameboy.cpu_lr35902` | cpu | `cpu_lr35902` | 4 | 5 | `route.bridge_m68k_to_gb` |
| `gameboy.ppu_dmg` | video | `raster_gameboy_ppu_dmg` | 3 | 2 | `route.v18.gameboy.ppu_dmg.gameboy.vram_8k` |
| `gameboy.vram_8k` | vram | `memory_bank` | 1 | 0 | `route.v18.gameboy.ppu_dmg.gameboy.vram_8k` |
| `gameboy.wram_8k` | memory | `memory_bank` | 0 | 1 | `gameboy.cpu_lr35902` at `0x0000c000` |
| `gamegear.cpu_z80a` | cpu | `cpu_z80` | 2 | 3 | `route.bridge_m68k_to_gg` |
| `gamegear.psg_stereo` | audio | `genesis_psg_sn76489` | 3 | 2 | `route.gamegear_cpu_z80a_to_audio` |
| `gamegear.ram_8k` | memory | `memory_bank` | 0 | 1 | `gamegear.cpu_z80a` at `0x00000000` |
| `gamegear.vdp_lcd` | video | `raster_gamegear_vdp_lcd` | 3 | 2 | `route.v18.gamegear.vdp_lcd.gamegear.vram_16k` |
| `gamegear.vram_16k` | vram | `memory_bank` | 1 | 0 | `route.v18.gamegear.vdp_lcd.gamegear.vram_16k` |
| `gbc.apu_cgb` | audio | `gb_apu` | 3 | 2 | `route.gbc_cpu_cgb_to_audio` |
| `gbc.cpu_cgb` | cpu | `cpu_lr35902` | 2 | 3 | `route.bridge_m68k_to_gbc` |
| `gbc.ppu_cgb` | video | `raster_gbc_ppu_cgb` | 3 | 2 | `route.v18.gbc.ppu_cgb.gbc.vram_16k` |
| `gbc.vram_16k` | vram | `memory_bank` | 1 | 0 | `route.v18.gbc.ppu_cgb.gbc.vram_16k` |
| `gbc.wram_32k` | memory | `memory_bank` | 0 | 1 | `gbc.cpu_cgb` at `0x0000c000` |
| `genesis.addon_svp` | helper | `addon_svp` | 1 | 1 | `route.m68k_to_genesis_addon_svp` |
| `genesis.boot_rom_128k` | rom | `memory_rom` | 0 | 1 | `genesis.cpu_m68000` at `0x00000000` |
| `genesis.cpu_m68000` | cpu | `m68000_moira` | 97 | 100 | `route.2600_input_to_m68k` |
| `genesis.cpu_z80a` | audio_cpu | `cpu_z80` | 3 | 4 | `route.m68k_to_z80` |
| `genesis.fm_ym2612` | audio | `genesis_fm_ym2612` | 3 | 2 | `route.z80_to_ym2612` |
| `genesis.psg_sn76489` | audio | `genesis_psg_sn76489` | 3 | 2 | `route.z80_to_psg` |
| `genesis.svp_dram_128k` | memory | `memory_bank` | 1 | 2 | `route.v19.3do.cpu_arm60.genesis.svp_dram_128k` |
| `genesis.vdp_315_5313` | video | `genesis_vdp` | 3 | 2 | `route.m68k_to_vdp` |
| `genesis.work_ram_64k` | memory | `memory_bank` | 1 | 2 | `route.v8_arm60_shared_ram` |
| `genesis.z80_sram_8k` | sound_ram | `memory_bank` | 0 | 1 | `genesis.cpu_z80a` at `0x00000000` |
| `intellivision.addon_ecs_psg` | audio | `ay3_8914` | 3 | 2 | `route.v6_intellivision_cpu_cp1610_000340` |
| `intellivision.cpu_cp1610` | cpu | `cpu_cp1610` | 3 | 4 | `route.bridge_m68k_to_intv` |
| `intellivision.ecs_ram_2k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_5d0000` |
| `intellivision.gram_512b` | vram | `memory_bank` | 1 | 0 | `route.v18.intellivision.stic_8900.intellivision.gram_512b` |
| `intellivision.psg_8914` | audio | `ay3_8914` | 3 | 2 | `route.intellivision_cpu_cp1610_to_audio` |
| `intellivision.ram_scratch_240b` | memory | `memory_bank` | 0 | 1 | `intellivision.cpu_cp1610` at `0x00000000` |
| `intellivision.stic_8900` | video | `raster_intellivision_stic_8900` | 3 | 2 | `route.v18.intellivision.stic_8900.intellivision.gram_512b` |
| `jaguar.cpu_m68000` | cpu | `m68000_moira` | 4 | 5 | `route.bridge_m68k_to_jaguar` |
| `jaguar.dram_2m` | memory | `memory_bank` | 2 | 1 | `route.v18.jaguar.tom_asic.jaguar.dram_2m` |
| `jaguar.jerry_asic` | audio_dsp | `console_dsp_audio` | 3 | 2 | `route.jaguar_cpu_m68000_to_audio` |
| `jaguar.jerry_local_ram_8k` | scratchpad | `memory_bank` | 1 | 1 | `route.v19.3do.cpu_arm60.jaguar.jerry_local_ram_8k` |
| `jaguar.tom_asic` | gpu | `raster_jaguar_tom_asic` | 3 | 2 | `route.v18.jaguar.tom_asic.jaguar.dram_2m` |
| `jaguar.tom_gpu` | sub_cpu | `jaguar_gpu` | 2 | 2 | `route.v13_tom_gpu_local` |
| `jaguar.tom_local_ram_4k` | scratchpad | `memory_bank` | 2 | 2 | `route.v13_tom_gpu_local` |
| `lynx.dram_64k` | memory | `memory_bank` | 1 | 1 | `route.v18.lynx.suzy_blitter.lynx.dram_64k` |
| `lynx.mikey_audio` | audio | `lynx_mikey_audio` | 3 | 2 | `route.lynx_mikey_cpu_to_audio` |
| `lynx.mikey_cpu` | cpu | `cpu_6502` | 2 | 3 | `route.bridge_m68k_to_lynx` |
| `lynx.suzy_blitter` | gpu | `raster_lynx_suzy_blitter` | 3 | 2 | `route.v18.lynx.suzy_blitter.lynx.dram_64k` |
| `n64.addon_expansion_rdram_4m` | memory | `memory_bank` | 2 | 2 | `route.v19.3do.cpu_arm60.n64.addon_expansion_rdram_4m` |
| `n64.ai` | audio | `console_dsp_audio` | 3 | 2 | `route.n64_to_ai` |
| `n64.cpu_vr4300` | cpu | `mips_vr4300` | 4 | 6 | `route.bridge_m68k_to_n64` |
| `n64.rdp` | gpu | `raster_n64_rdp` | 3 | 2 | `route.v18.n64.rdp.n64.rdram_4m` |
| `n64.rdram_4m` | memory | `memory_bank` | 3 | 1 | `route.v18.n64.rdp.n64.rdram_4m` |
| `n64.rsp` | sub_cpu | `n64_rsp_scalar` | 3 | 3 | `route.v13_rsp_fetch` |
| `n64.rsp_dmem_4k` | scratchpad | `memory_bank` | 2 | 2 | `route.v13_rsp_data` |
| `n64.rsp_imem_4k` | scratchpad | `memory_bank` | 1 | 1 | `route.v13_rsp_fetch` |
| `n64.vi` | video | `raster_n64_vi` | 3 | 2 | `route.v18.n64.vi.n64.rdram_4m` |
| `neogeo.cpu_m68000` | cpu | `m68000_moira` | 2 | 3 | `route.bridge_m68k_to_neogeo` |
| `neogeo.cpu_z80a` | audio_cpu | `cpu_z80` | 4 | 3 | `route.v7_neogeo_z80a_command` |
| `neogeo.fm_ym2610` | audio | `console_dsp_audio` | 4 | 3 | `route.neogeo_cpu_m68000_to_audio` |
| `neogeo.lspc2_video` | video | `raster_neogeo_lspc2_video` | 3 | 2 | `route.v18.neogeo.lspc2_video.neogeo.vram_68k` |
| `neogeo.vram_68k` | vram | `memory_bank` | 1 | 0 | `route.v18.neogeo.lspc2_video.neogeo.vram_68k` |
| `neogeo.work_ram_64k` | memory | `memory_bank` | 0 | 1 | `neogeo.cpu_m68000` at `0x00000000` |
| `neogeo.z80_ram_2k` | sound_ram | `memory_bank` | 1 | 1 | `route.v7_neogeo_z80a_ram` |
| `nes.addon_mmc3` | cartridge | `addon_mmc3` | 2 | 2 | `route.v6_genesis_cpu_m68000_460000` |
| `nes.addon_mmc5` | audio | `console_dsp_audio` | 2 | 2 | `route.nes_addon_mmc5_to_mixer` |
| `nes.addon_n163` | audio | `wavetable_psg` | 2 | 2 | `route.nes_addon_n163_to_mixer` |
| `nes.addon_sunsoft5b` | audio | `ay3_8914` | 2 | 2 | `route.nes_addon_sunsoft5b_to_mixer` |
| `nes.addon_vrc6` | audio | `addon_vrc6` | 2 | 2 | `route.nes_addon_vrc6_to_mixer` |
| `nes.addon_vrc7` | audio | `addon_ym2413` | 2 | 2 | `route.nes_addon_vrc7_to_mixer` |
| `nes.apu_2a03` | audio | `nes_apu` | 3 | 2 | `route.nes_to_apu` |
| `nes.boot_rom_32k` | rom | `memory_rom` | 0 | 1 | `nes.cpu_2a03` at `0x00008000` |
| `nes.cpu_2a03` | cpu | `cpu_6502` | 2 | 10 | `route.m68k_to_nes` |
| `nes.fds_chr_ram_8k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_5a0000` |
| `nes.fds_prg_ram_32k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_590000` |
| `nes.mmc5_exram_1k` | memory | `memory_bank` | 1 | 2 | `route.v19.3do.cpu_arm60.nes.mmc5_exram_1k` |
| `nes.ppu_2c02` | video | `raster_nes_ppu_2c02` | 3 | 2 | `route.v18.nes.ppu_2c02.nes.vram_2k` |
| `nes.ram_2k` | memory | `memory_bank` | 0 | 1 | `nes.cpu_2a03` at `0x00000000` |
| `nes.vram_2k` | vram | `memory_bank` | 1 | 0 | `route.v18.nes.ppu_2c02.nes.vram_2k` |
| `ngpc.cpu_tlcs900h` | cpu | `cpu_tlcs900h` | 2 | 3 | `route.bridge_m68k_to_ngpc` |
| `ngpc.cpu_z80a` | audio_cpu | `cpu_z80` | 4 | 3 | `route.v7_ngpc_z80a_command` |
| `ngpc.k2ge_video` | video | `raster_ngpc_k2ge_video` | 3 | 2 | `route.v18.ngpc.k2ge_video.ngpc.vram_16k` |
| `ngpc.ram_12k` | memory | `memory_bank` | 0 | 1 | `ngpc.cpu_tlcs900h` at `0x00000000` |
| `ngpc.t6w28_psg` | audio | `genesis_psg_sn76489` | 4 | 3 | `route.ngpc_cpu_tlcs900h_to_audio` |
| `ngpc.vram_16k` | vram | `memory_bank` | 1 | 0 | `route.v18.ngpc.k2ge_video.ngpc.vram_16k` |
| `ngpc.z80_ram_4k` | sound_ram | `memory_bank` | 1 | 1 | `route.v7_ngpc_z80a_ram` |
| `odyssey2.cpu_8048` | cpu | `cpu_8048` | 2 | 3 | `route.bridge_m68k_to_o2` |
| `odyssey2.ram_ext_128b` | memory | `memory_bank` | 1 | 1 | `route.v18.odyssey2.vdc_8244.odyssey2.ram_ext_128b` |
| `odyssey2.vdc_8244` | video | `raster_odyssey2_vdc_8244` | 3 | 2 | `route.v18.odyssey2.vdc_8244.odyssey2.ram_ext_128b` |
| `odyssey2.vdc_sound` | audio | `odyssey2_audio` | 3 | 2 | `route.odyssey2_cpu_8048_to_audio` |
| `pce.addon_arcade_ram_2m` | memory | `memory_bank` | 1 | 2 | `route.v19.3do.cpu_arm60.pce.addon_arcade_ram_2m` |
| `pce.cd_work_ram_64k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_5f0000` |
| `pce.cpu_huc6280` | cpu | `cpu_6502` | 2 | 4 | `route.bridge_m68k_to_pce` |
| `pce.psg_huc6280` | audio | `wavetable_psg` | 3 | 2 | `route.pce_cpu_huc6280_to_audio` |
| `pce.ram_8k` | memory | `memory_bank` | 0 | 1 | `pce.cpu_huc6280` at `0x00000000` |
| `pce.super_system_ram_192k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_600000` |
| `pce.vce_huc6260` | video | `raster_pce_vce_huc6260` | 3 | 2 | `route.v18.pce.vce_huc6260.pce.vram_64k` |
| `pce.vdc_huc6270` | video | `raster_pce_vdc_huc6270` | 3 | 2 | `route.v18.pce.vdc_huc6270.pce.vram_64k` |
| `pce.vram_64k` | vram | `memory_bank` | 2 | 0 | `route.v18.pce.vce_huc6260.pce.vram_64k` |
| `ps1.cpu_r3000a` | cpu | `mips_r3000a` | 6 | 7 | `route.bridge_m68k_to_ps1` |
| `ps1.dma` | io | `ps1_dma` | 4 | 2 | `route.v22.ps1.cpu_r3000a.ps1.dma` |
| `ps1.gpu` | gpu | `ps1_gpu` | 7 | 3 | `route.v10_snes_addon_st018_gp0_gp1` |
| `ps1.gte_cop2` | sub_cpu | `ps1_gte` | 1 | 0 | `route.ps1_gte_cop2` |
| `ps1.main_ram_2m` | memory | `memory_bank` | 3 | 2 | `route.v20.board.media_drive.ps1.main_ram_2m` |
| `ps1.mdec` | video | `ps1_mdec` | 2 | 1 | `route.v22.ps1.cpu_r3000a.ps1.mdec` |
| `ps1.pocketstation_sram_2k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_7b0000` |
| `ps1.spu` | audio_dsp | `ps1_spu` | 3 | 2 | `route.ps1_to_audio` |
| `ps1.spu_ram_512k` | sound_ram | `memory_bank` | 2 | 1 | `route.v19.3do.cpu_arm60.ps1.spu_ram_512k` |
| `ps1.vram_1m` | vram | `memory_bank` | 2 | 0 | `route.v10_ps1_vram` |
| `saturn.addon_backup_512k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_730000` |
| `saturn.addon_ram_cart_1m` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_630000` |
| `saturn.addon_ram_cart_4m` | memory | `memory_bank` | 2 | 2 | `route.v19.3do.cpu_arm60.saturn.addon_ram_cart_4m` |
| `saturn.cpu_m68ec000` | audio_cpu | `m68000_moira` | 2 | 3 | `route.bridge_m68k_to_sat68k` |
| `saturn.cpu_sh2_master` | cpu | `sh2_core` | 2 | 3 | `route.bridge_m68k_to_saturn` |
| `saturn.cpu_sh2_slave` | sub_cpu | `sh2_core` | 1 | 1 | `route.v12_saturn_sh2_slave_ram` |
| `saturn.scsp_fh1` | audio_dsp | `console_dsp_audio` | 3 | 2 | `route.saturn_cpu_m68ec000_to_audio` |
| `saturn.scu` | helper | `raster_saturn_scu` | 4 | 2 | `route.v18.saturn.scu.saturn.work_ram_high_1m` |
| `saturn.sound_ram_512k` | sound_ram | `memory_bank` | 0 | 1 | `saturn.cpu_m68ec000` at `0x00000000` |
| `saturn.vdp1` | gpu | `saturn_vdp1` | 4 | 2 | `route.v15_3do_cpu_arm60_vdp1` |
| `saturn.vdp1_vram_512k` | vram | `memory_bank` | 5 | 2 | `route.v15_3do_cpu_arm60_vram` |
| `saturn.vdp2` | video | `saturn_vdp2` | 4 | 2 | `route.v17_3do_cpu_arm60_vdp2` |
| `saturn.vdp2_vram_512k` | vram | `memory_bank` | 4 | 2 | `route.v17_3do_cpu_arm60_vram` |
| `saturn.work_ram_high_1m` | memory | `memory_bank` | 4 | 2 | `route.v12_saturn_sh2_master_ram` |
| `saturn.work_ram_low_1m` | memory | `memory_bank` | 3 | 2 | `route.v15_3do_cpu_arm60_low` |
| `sega32x.cpu_sh2_master` | sub_cpu | `sh2_core` | 3 | 3 | `route.bridge_m68k_to_32x` |
| `sega32x.cpu_sh2_slave` | sub_cpu | `sh2_core` | 1 | 1 | `route.v12_sega32x_sh2_slave_ram` |
| `sega32x.fb_dram_0_128k` | vram | `memory_bank` | 3 | 2 | `route.v14_3do_cpu_arm60_fb0` |
| `sega32x.fb_dram_1_128k` | vram | `memory_bank` | 3 | 2 | `route.v14_3do_cpu_arm60_fb1` |
| `sega32x.pwm_audio` | audio | `sega32x_pwm` | 3 | 2 | `route.sega32x_to_audio` |
| `sega32x.sdram_256k` | memory | `memory_bank` | 2 | 2 | `route.v12_sega32x_sh2_master_ram` |
| `sega32x.vdp_315_5781` | video | `sega32x_vdp_direct` | 5 | 2 | `route.v14_3do_cpu_arm60_vdp` |
| `segacd.asic_315_5548` | gpu | `raster_segacd_asic_315_5548` | 3 | 2 | `route.v18.segacd.asic_315_5548.segacd.word_ram_256k` |
| `segacd.cpu_m68000_sub` | sub_cpu | `m68000_moira` | 2 | 3 | `route.bridge_m68k_to_segacd` |
| `segacd.pcm_ram_64k` | sound_ram | `memory_bank` | 1 | 1 | `route.v19.3do.cpu_arm60.segacd.pcm_ram_64k` |
| `segacd.pcm_rf5c164` | audio | `console_dsp_audio` | 3 | 2 | `route.segacd_cpu_m68000_sub_to_audio` |
| `segacd.prg_ram_512k` | memory | `memory_bank` | 0 | 1 | `segacd.cpu_m68000_sub` at `0x00000000` |
| `segacd.word_ram_256k` | memory | `memory_bank` | 1 | 0 | `route.v18.segacd.asic_315_5548.segacd.word_ram_256k` |
| `sms.addon_ym2413` | audio | `addon_ym2413` | 2 | 2 | `route.sms_addon_ym2413_to_mixer` |
| `sms.cpu_z80a` | cpu | `cpu_z80` | 2 | 4 | `route.bridge_m68k_to_sms` |
| `sms.psg_sn76489` | audio | `genesis_psg_sn76489` | 3 | 2 | `route.sms_to_audio` |
| `sms.ram_8k` | memory | `memory_bank` | 0 | 1 | `sms.cpu_z80a` at `0x00000000` |
| `sms.vdp_315_5124` | video | `raster_sms_vdp_315_5124` | 3 | 2 | `route.v18.sms.vdp_315_5124.sms.vram_16k` |
| `sms.vram_16k` | vram | `memory_bank` | 1 | 0 | `route.v18.sms.vdp_315_5124.sms.vram_16k` |
| `snes.addon_cx4` | helper | `addon_cx4` | 1 | 1 | `route.m68k_to_snes_addon_cx4` |
| `snes.addon_dsp1` | helper | `addon_dsp1` | 1 | 1 | `route.m68k_to_snes_addon_dsp1` |
| `snes.addon_dsp2` | cartridge | `addon_dsp2` | 2 | 2 | `route.v6_genesis_cpu_m68000_442000` |
| `snes.addon_obc1` | cartridge | `addon_obc1` | 2 | 2 | `route.v6_genesis_cpu_m68000_440000` |
| `snes.addon_sa1` | sub_cpu | `cpu_6502` | 1 | 2 | `route.bridge_m68k_to_sa1` |
| `snes.addon_sdd1` | helper | `addon_sdd1` | 2 | 2 | `route.m68k_to_snes_addon_sdd1` |
| `snes.addon_spc7110` | helper | `addon_spc7110` | 1 | 1 | `route.m68k_to_snes_addon_spc7110` |
| `snes.addon_srtc` | cartridge | `addon_srtc` | 2 | 2 | `route.v6_genesis_cpu_m68000_442010` |
| `snes.addon_st018` | sub_cpu | `cpu_arm32` | 41 | 42 | `route.bridge_m68k_to_st018` |
| `snes.addon_superfx` | sub_cpu | `cpu_superfx` | 1 | 2 | `route.bridge_m68k_to_superfx` |
| `snes.aram_64k` | sound_ram | `memory_bank` | 0 | 1 | `snes.cpu_spc700` at `0x00000000` |
| `snes.bs_psram_512k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_500000` |
| `snes.bs_sram_32k` | memory | `memory_bank` | 2 | 2 | `route.v6_genesis_cpu_m68000_580000` |
| `snes.cpu_5a22` | cpu | `cpu_6502` | 1 | 2 | `route.bridge_m68k_to_snes5a22` |
| `snes.cpu_spc700` | audio_cpu | `snes_spc700` | 2 | 2 | `route.m68k_to_spc700` |
| `snes.dsp_sdsp` | audio_dsp | `snes_sdsp` | 3 | 1 | `route.spc700_to_sdsp` |
| `snes.ppu1_5c77` | video | `raster_snes_ppu1_5c77` | 3 | 2 | `route.v18.snes.ppu1_5c77.snes.vram_64k` |
| `snes.ppu2_5c78` | video | `raster_snes_ppu2_5c78` | 3 | 2 | `route.v18.snes.ppu2_5c78.snes.vram_64k` |
| `snes.sa1_iram_2k` | scratchpad | `memory_bank` | 0 | 1 | `snes.addon_sa1` at `0x00000000` |
| `snes.st018_ram_16k` | scratchpad | `memory_bank` | 0 | 1 | `snes.addon_st018` at `0x00000000` |
| `snes.superfx_ram_64k` | memory | `memory_bank` | 0 | 1 | `snes.addon_superfx` at `0x00000000` |
| `snes.vram_64k` | vram | `memory_bank` | 2 | 0 | `route.v18.snes.ppu1_5c77.snes.vram_64k` |
| `snes.wram_128k` | memory | `memory_bank` | 0 | 1 | `snes.cpu_5a22` at `0x00000000` |
| `wsc.cpu_v30mz` | cpu | `cpu_v30mz` | 2 | 3 | `route.bridge_m68k_to_wsc` |
| `wsc.sphinx_audio` | audio | `wavetable_psg` | 3 | 2 | `route.wsc_cpu_v30mz_to_audio` |
| `wsc.sphinx_video` | video | `raster_wsc_sphinx_video` | 3 | 2 | `route.v18.wsc.sphinx_video.wsc.sram_64k` |
| `wsc.sram_64k` | memory | `memory_bank` | 1 | 1 | `route.v18.wsc.sphinx_video.wsc.sram_64k` |
