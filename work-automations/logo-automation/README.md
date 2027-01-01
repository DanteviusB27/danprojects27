# Logo Automation

An AI skill that takes an event page from missing or outdated logos to approved, live files.

## Problem
Updating event logos by hand means finding each one, checking it is current, resizing it, naming it to match the event and uploading it. Finding the logos takes the longest.

## What I built
A reusable Claude skill that works in the browser, with no coding needed to run it:

1. Reads the event page and finds logos that are missing, blurry, outdated or the wrong size.
2. Sources replacements from official team sites, using free sources only.
3. Checks each team's mark against a public sports reference.
4. Builds files at the exact size with clean transparent edges.
5. Creates a review page showing before and after.
6. Uploads approved files to cloud storage and confirms each one loads.
7. Logs the case and the time spent.

```mermaid
flowchart LR
    A[Event page] --> B[Find problems] --> C[Source logos] --> D[Verify] --> E[Resize] --> F{Human approval}
    F -->|Approved| G[Upload and check] --> H[Case log]
    F -->|Changes| C
```

## Guardrails
- Nothing is uploaded without approval, and nothing is deleted.
- Passwords are never requested or stored; the person signs in.
- Anything it cannot verify is flagged, not guessed.

## Result
A repeatable process a team can share, with time recorded on each case so the savings can be measured.

*No client files, names or internal details are included here.*
