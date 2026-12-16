# Change validation: post vs post-unplanned

**Verdict: FAIL - regressions found, consider rollback**  
4 regressions, 0 planned changes, 0 other state changes.

## Regressions

| Device | Type | Item | Before | After |
|---|---|---|---|---|
| dc-leaf-01 | bgp | 198.51.100.5 | Established (6 pfx) | Idle (0 pfx) |
| edge-rtr-01 | bgp | 198.51.100.6 | Established (6 pfx) | Idle (Admin) (0 pfx) |
| edge-rtr-02 | bgp | 198.51.100.1 | Established (8 pfx) | Established (4 pfx) |
| edge-rtr-02 | bgp | 198.51.100.10 | Established (8 pfx) | Established (4 pfx) |

