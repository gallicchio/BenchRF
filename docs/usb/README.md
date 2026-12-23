# The USB IDs: a request to pid.codes, for Jason to send

[pid.codes](https://pid.codes/howto/) gives USB product IDs under its vendor ID 0x1209 to open projects, free. This folder holds the
request for both bench boards, laid out as that repository wants it. **It has not been sent, and nobody sends it but Jason.**

| Board | ID proposed | Free on 2026-12-23 |
|---|---|---|
| BenchRF | 1209:BE4F | yes: no page at `1209/BE4F` |
| BenchPower | 1209:BE50 | yes: no page at `1209/BE50` |

**Before sending:**

- Both repositories must be public, with the design files, the firmware and a `LICENSE` in them. pid.codes rejects a request that is early.
- The organisation is called `gallicchio` here. Another name goes into the folder under `org/` and the `owner:` lines of both pages.
- Read BenchPower's page: it was written from outside that project.

**To send:** fork `github.com/pidcodes/pidcodes.github.com`, copy `org/` and `1209/` from here into it, commit, open a pull request.
They warn that a first request for more than one ID may be asked to say why: two boards, two sets of commands, used on one PC at once.

**When it is granted:** `firmware/src/usb_ids.h` here, and its like in BenchPower. Until then both boards carry 1209:0001, a test ID that
"MUST NOT be used on any device that will be redistributed, sold, or manufactured". Two boards with the same test ID on one PC are told
apart by `*IDN?` or the USB product name, not by the ID.
