---
name: conference-scoped-athletics-ticketing-brief
description: "Set up a recurring weekly brief on college athletics ticketing/fan-experience news, scoped to a chosen conference tier (e.g. CORE/non-P4 or Power 4), delivered as a scheduled task that updates a dated, dropdown-organized Notion page."
---

# Conference-Scoped Athletics Ticketing Brief

## Trigger
Use when the user wants a recurring (usually weekly) news brief about college athletics ticketing/fan-experience/revenue topics, scoped to either:
- "CORE" schools (Group of 5, FCS, D-II, D-III, NAIA, FBS independents — i.e. NOT Power 4), or
- Power 4 schools (ACC, Big Ten, Big 12, SEC), or
- any other named conference subset.

## Steps
1. Clarify scope precisely: which conferences/divisions are IN vs OUT, sports covered (revenue + Olympic sports), topics to include (ticketing platform deals, dynamic pricing, secondary marketplace, promotions/theme nights, mini-plans/group sales, broader industry trends) and explicitly excluded topics (coaching changes, scandals, NIL, realignment).
2. Research via WebSearch/WebFetch, strictly limited to the requested look-back window (commonly 7 days). Verify article dates — don't include stale results just because they rank well in search.
3. Write the brief in a consistent format: clear section headers (Ticketing & Distribution / Fan Experience & Gameday Innovation / Broader Context), bolded headline + 1-2 sentence summary + a "Why it matters" blockquote per item, ending with a Sources list of markdown links. Keep each section skimmable (~half a page).
4. Deliver as a markdown file via SendUserFile.
5. If the user wants it recurring: create a scheduled task (via create_trigger, NOT local cron) with a self-contained prompt reproducing the full scope/format instructions above (each firing is a fresh session with no memory of this conversation).
6. If the user wants it synced to Notion: create a Notion page with a "📌 Latest Briefing — Week of [date]" section at top and a "🗂️ Past Briefings" section below. Each week's scheduled run should: (a) move the outgoing week's content into a new toggle block under Past Briefings, titled with that week's date range, placed at the top (most recent first), and (b) replace the Latest Briefing section with the new week's content. Include this exact migration instruction in the scheduled task's prompt so future unattended runs perform it correctly.
7. Remind the user that Notion's view-only share-link permission must be set manually from Notion's own Share menu — no MCP tool controls that setting.
8. If the user wants a parallel brief for a different conference scope (e.g. both CORE and P4 versions), replicate the same page layout and scheduled-task pattern under a differently named page/task rather than merging scopes into one brief.

## Verification
- Confirm the Notion page renders with real headers/paragraph breaks/dividers (not a wall of run-together text) — this requires actual newline characters in the content string, not literal escaped `\n` text.
- Confirm the scheduled task's cron time matches the user's stated timezone-converted preference.
- Spot check that included items fall inside the stated look-back window and conference scope before delivering.