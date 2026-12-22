# NSFU-BH development

Read [README.md](README.md), [the hardware map](docs/machine.md) and the
[BootHush game development guide](https://github.com/segaboy/boothush/blob/a85c1858469b8ab95043ed1b6d7faf7745da7e95/docs/game-development.md).
Check the game and engine Git roots and pending changes separately.

- Keep the `game.json` ID stable. Preserve the hardware pins in
  `project.lock.json`, `boards/nsfu-v19.bhm` and `scripts/roster.py`.
  The BootHush checkout must contain the `minimum_boothush_revision`. Report
  missing history or a missing v19 board. Do not silently build v17.
- Keep game logic on the guest in `src/`. Put shared runtime changes in
  BootHush with a regression test. Keep `LICENSE` and `NOTICE` intact.
- Keep original media read-only outside Git. Use fresh directories under
  the workspace's `Builds/org.segaboy.nsfu-bh/` for all derived data,
  packages, saves, evidence and diagnostics. Use synthetic data for CI.
- Run the README project check and the v19 `--fixture` build. Test that
  exact output with `scripts/check_machine.py` headlessly. Preserve the
  previous passing package. Record the tested revision, hosts, paths and
  limits. The native package is a directory. Report the separate stock cartridge test only after the SDK validates and boots it.
- Update project metadata and the engineering log for release changes.
  Open an interactive window, push or publish only when requested.
