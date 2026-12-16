# Change validation: pre vs post

**Verdict: PASS - no regressions**  
0 regressions, 3 planned changes, 2 other state changes.

## Planned changes (declared with --expect)

| Device | Type | Item | Before | After |
|---|---|---|---|---|
| dc-leaf-01 | bgp | 198.51.100.5 | Established (5 pfx) | Established (6 pfx) |
| edge-rtr-01 | interface | Loopback20 | absent | up |
| edge-rtr-02 | bgp | 198.51.100.1 | Established (7 pfx) | Established (8 pfx) |

## Other changes (review, not necessarily bad)

| Device | Type | Item | Before | After |
|---|---|---|---|---|
| dc-leaf-01 | bgp | 198.51.100.9 | Established (5 pfx) | Established (6 pfx) |
| edge-rtr-02 | bgp | 198.51.100.10 | Established (7 pfx) | Established (8 pfx) |

