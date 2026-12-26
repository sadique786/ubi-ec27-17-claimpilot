# M4 evidence: the screens at 1280 and 375 px

Taken on 26 December 2026 in Claude's cloud workspace, in Chromium, from the production build of the frontend against the real backend. The database held the 10,000 synthetic claims of one pipeline run. No screen scrolled sideways at either width.

| Screen | Shows | 1280 px | 375 px |
|---|---|---|---|
| Sign in | The only screen without a login | [open](login-1280.png) | [open](login-375.png) |
| Claims queue | Live counts per queue, filters, claims (cards on a phone) | [open](queue-1280.png) | [open](queue-375.png) |
| Claims queue, filtered | Thefts, highest score first | [open](queue-filtered-1280.png) | [open](queue-filtered-375.png) |
| Claim detail | A theft that the rules refer to a person, with three indicators | [open](claim-1280.png) | [open](claim-375.png) |
| New claim | The question after the same incident is entered again | [open](new-claim-repeat-1280.png) | [open](new-claim-repeat-375.png) |
| New claim, saved | The claim with its rule results and history | [open](new-claim-saved-1280.png) | [open](new-claim-saved-375.png) |
| Overview | Live work and the three charts of the last pipeline run | [open](overview-1280.png) | [open](overview-375.png) |
| Data quality | The seven checks, and the run history that only a team leader sees | [open](data-quality-1280.png) | [open](data-quality-375.png) |

The pictures were reduced to 128 colours to keep the repository small; nothing else was changed.

Queue timing in the browser: [AC-05](../ac05/claude-workspace-browser.md).
