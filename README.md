![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# microPIO

A tiny programmable-I/O engine for the Tiny Tapeout micro tile (clk, rst_n, 8 inputs, 8 outputs, no bidirectional pins).
Three 6-bit instructions run in a ring, one per clock, and bit-bang two output pins with exact timing: SPI, UART-like
serial, PWM and similar protocols, with no CPU.

- 8 opcodes: `JMP` / `JMP x--`, `WAIT`, `SHIFT` (with auto-pull), `SET_PIN` (with side-set), `SET_X`, `PULL`, `DELAY`, `INV`
- a shared 4-bit shift register on `uo[7:4]`, `SR_DONE` and `STALLED` status outputs
- the program is loaded through the input pins (PROG_MODE + STROBE), three instructions, no external memory
- [Datasheet: instruction set, programming procedure, SPI example, pins](docs/info.md)
- `src/project.v`: one file, `tt_um_micro_pio`, 29 flip-flops, about 1850 um2 in a rough yosys + sky130 estimate
- `test/`: `make -B` runs directed tests and random programs against a cycle-exact Python model (`test/model.py`)


## About Tiny Tapeout

Tiny Tapeout is an educational project that makes it easier and cheaper than ever to get your digital and analog designs manufactured on a real chip. Learn more at https://tinytapeout.com.

## Enable GitHub actions to build the results page

- [Enabling GitHub Pages](https://tinytapeout.com/faq/#my-github-action-is-failing-on-the-pages-part)

## Resources

- [FAQ](https://tinytapeout.com/faq/)
- [Digital design lessons](https://tinytapeout.com/digital_design/)
- [Learn how semiconductors work](https://tinytapeout.com/siliwiz/)
- [Join the community](https://tinytapeout.com/discord)
- [Build your design locally](https://www.tinytapeout.com/guides/local-hardening/)

## What next?

- [Submit your design to the next shuttle](https://app.tinytapeout.com/).
- Edit [this README](README.md) and explain your design, how it works, and how to test it.
- Share your project on your social network of choice:
  - LinkedIn [#tinytapeout](https://www.linkedin.com/search/results/content/?keywords=%23tinytapeout) [@TinyTapeout](https://www.linkedin.com/company/100708654/)
  - Mastodon [#tinytapeout](https://chaos.social/tags/tinytapeout) [@matthewvenn](https://chaos.social/@matthewvenn)
  - X (formerly Twitter) [#tinytapeout](https://twitter.com/hashtag/tinytapeout) [@tinytapeout](https://twitter.com/tinytapeout)
  - Bluesky [@tinytapeout.com](https://bsky.app/profile/tinytapeout.com)
