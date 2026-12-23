# Run the tests in CI

Type: task
Status: open
Blocked by: 12, 13

## Question

AFK to build; pushing it is the user's step. A workflow that runs the routine suite on each push to
`develop`, which today has no test job at all.

Done when: the job installs the pinned environment, runs the routine suite with read-only
permissions and actions pinned to commits, and records each file's seconds for later sharding. The
architecture tier's standing failures are listed as known, not hidden.
