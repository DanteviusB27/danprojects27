# Building a New PYO Seat Map from a Reference Image — ticketing-platform Skill

## Overview

This skill covers **building a brand-new seat map SVG from scratch**, as opposed to editing an existing one (see the companion `PYO_Seat_Maps` editing skill for that). It was reverse-engineered by auditing a completed build — `REFERENCE_BUILD` (a venue client examples/(EVENT) event: 34 round/high-top tables + one chair row) — line by line against its own XML, raw SVG export, and the map team's hand-drawn reference PDF, to document exactly how the finished file was constructed.

**The core principle: three input files play three completely different roles. Confusing them is the most common way to build a wrong map.**

| Input | What it actually gives you | What it does NOT give you |
|---|---|---|
| **XML** | Ground truth for section codes, seat counts, row structure, price-level codes, and price-level titles/colors | Any visual layout information at all |
| **Raw SVG** | Ground truth for exact seat *identity* per section (`row:seat:priceLevel` desc codes) and confirms XML's counts | **Real positions.** Raw SVG seat coordinates are a meaningless flat export grid — do not use them for layout |
| **Reference image (PDF/PNG/JPG)** | Ground truth for the *actual physical layout* — where each table/section sits, room architecture, numbering scheme, color-by-price-level convention | Exact seat counts or price-level codes (read those from the XML) |

---

## Step 0 — Read all three inputs before touching the SVG

1. **Parse the XML** into a table of `levelSectionCd → {seatCount (true, from actual `SeatPLVo` entries, not the attribute), rowCount, x, y, rotation, priceLevelCd per seat}`. Also pull the `PriceLevelVo` list (`priceLevelCd → title, rgb`).
2. **Parse the raw SVG.** For each section, extract the ordered list of `desc` codes (`row:seat:priceLevel`) — this is what tells you how many seats each section really has and what price level each carries. Confirm this matches the XML's true count per section (Skill 1's standard gap-analysis). **Discard the raw `cx`/`cy` values** — real raw-export files just lay every section out in a flat left-to-right, top-to-bottom grid (fixed spacing, e.g. 4 seats in a straight line 16px apart) with zero relationship to the real room.
3. **Study the reference image.** Identify:
   - How many distinct sections/tables there are, and their approximate physical arrangement (rows, arcs, fans, grids)
   - The room's architectural features that need to be traced (walls, doors, stairs, bar, stage, furniture)
   - The color-per-price-level convention actually used in the image (cross-check against the XML's `PriceLevelVo` colors — **do not assume they match**; see the pitfall below)
   - Any numbering/labeling scheme layered on top of the sections

---

## Step 1 — Build the file's layer structure

A built-from-scratch PYO map uses the same two-top-level-group convention as every edited map:

```
<svg>
  <g id="background">
    <g id="outline">  ← hand-traced room architecture (walls, stairs, bar, stage, furniture)
    <g id="map">      ← ONE clickable/visual hit-shape per section
    <g id="[furniture]"> ← optional extra named sub-groups for large individual set pieces (e.g. "piano")
  <g id="seats">
    <g id="SECTION_CODE"> × N   ← one group per section, containing its label + individual seat circles
</svg>
```

### `background > outline`
Hand-trace the room's walls, doors, stairs, bar counter, stage, and any other fixed architecture directly from the reference image, to scale, as `<polyline>`/`<line>` elements. This is manual CAD-style tracing — there's no shortcut or data source for it; it comes entirely from the reference image. Use thin, mostly-black strokes (varying stroke-width for wall-thickness vs. detail lines, e.g. `1.44` for main walls, `0.12`–`0.36` for fixtures) so the architecture reads as background context, not foreground.

### `background > map`
This is the actual clickable hit-area layer, and its **shape depends on the section type**:

- **Round tables:** one roughly-circular hand-drawn path per table (Illustrator-style, built from `c`/`s` bezier curves rather than a perfect mathematical circle — real diameter in the reference build was ~45–56px). Center it at the table's true position per the reference image.
- **Linear/curved chair rows:** one elongated band-shaped path spanning the full row, following the same curve as the physical row (e.g. a stage-front curve).
- Style: `fill:none; stroke:#CCCCCC; stroke-width:4` (or venue's established border convention) — a visible grey outline, no fill. This matches the border convention used across every other PYO map in this family, whether the section is round or rectangular.
- Path `id` convention: `SECTIONCODE_1_` (matching the Illustrator export suffix pattern seen throughout this map family).

### `background > [named furniture group]`
Large individual visual set-pieces that aren't part of the wall tracing but also aren't sections (a piano, a DJ booth, a photo backdrop) get their own small named group, drawn the same hand-traced way.

---

## Step 2 — Build `seats`: one group per section

For each section, in XML/raw-SVG order:

```xml
<g id="SECTION_CODE">
  <desc>SECTION_CODE</desc>
  <text transform="matrix(1 0 0 1 X Y)" class="[label style]">SECTION_CODE</text>
  <circle class="[price-level color class]" cx="..." cy="..." r="6">
    <desc>row:seat:priceLevel</desc>
  </circle>
  ... one circle per seat, using the row:seat:priceLevel desc pulled from the raw SVG/XML (not raw SVG positions) ...
</g>
```

### Placing seats around a round table (the pattern that isn't obvious from the data)

Measured directly from a real 4-top round table in the reference build: the four seats are **not** evenly spaced on a single circle. They sit at **two alternating radii** from the table center — two seats at ~17px, two at ~27px, roughly opposite each other — because each seat-dot represents a chair *icon* (seat + back), and depending on which side of the icon the dot sits, its distance from the table center differs. Don't place seats on a perfect circle; alternate a near/far radius pattern around the table, rotated to match the table's orientation in the reference image.

For an N-top table, generalize this as: distribute N seats around the table's edge at roughly-even angular spacing, with a consistent per-seat "near/far" radius alternation matching the chair-icon convention your venue's other built maps already use — check a couple of neighboring tables in the same file family to confirm the exact radii before assuming.

### Placing seats along a linear/curved row

Space seats evenly along the row's real physical curve (matching the `map`-layer band drawn for that section), not in a mathematically straight line unless the room truly is straight there — the reference build's chair row followed a gentle stage-front curve, with y-coordinates drifting a few px across the row to match it.

### Seat/text styling
- Seat circles: `r="6"`, filled with the section's price-level color, `fill-opacity:0.5`.
- Section label text: small (`~12px`), positioned near the section's visual center; font/class matches the family convention (`ArialMT`, or venue-specific).

---

## Step 3 — Price-level color mapping (verify, don't assume)

Build one CSS class per `priceLevelCd`, named sequentially in the file's existing `st#` numbering scheme, `fill:#RRGGBB; fill-opacity:0.5`.

**Pitfall confirmed in the reference build:** the XML's `PriceLevelVo rgb` value does not always match the color actually used in the finished file. In `REFERENCE_BUILD`, price level 1 ("VIP") is defined in the XML as `rgb="8388608"` (`#800000`, dark maroon) — but the shipped file colors VIP seats `#000080` (navy blue), because that's what the *raw SVG export* used inline, and the color got carried through from there rather than recalculated from the XML. Price levels 2 and 3 matched their XML colors exactly in this same file. **Always check both sources and decide deliberately which one wins — don't assume they agree, and don't silently pick one without checking.** Cross-reference against the reference image's actual visible colors as the tie-breaker where the two data sources disagree.

---

## Step 4 — Verification checklist (before calling it done)

Run the full audit from the companion editing skill, plus these build-specific checks:

- [ ] Every XML section has a matching `seats` group with the exact true seat count (row:seat:priceLevel desc count, not the `seatCount` attribute)
- [ ] Every XML section has a matching `map`-layer hit-area shape
- [ ] No section's seat dots sit outside its own `map`-layer shape's bounding box
- [ ] Price-level colors checked against **both** XML and reference image; any mismatch between XML and raw-SVG-inline-color is a deliberate choice, documented
- [ ] Well-formed XML: `xml.etree`, `xmllint`, `lxml` all pass
- [ ] No duplicate element IDs (DOM-based check, not regex)
- [ ] No invalid shape-in-shape nesting (DOM-based check)
- [ ] Render the file (e.g. `cairosvg` with an explicit white `background_color`) and visually compare against the reference image — table/section count, relative positions, and color-coding should all read as a clear match
- [ ] If the reference image is marked **"ROUGH DRAFT — DO NOT BUILD"** or similar, flag this explicitly before treating it as final — confirm with the requester that a build-ready version exists or that the draft has since been approved

---

## Quick Reference: New-Build vs. Edit-Existing

| | New build (this skill) | Editing existing map (companion skill) |
|---|---|---|
| Starting point | XML + raw SVG + reference image, no existing target file | An existing SVG that needs correcting |
| Raw SVG's role | Seat identity/count source only; positions discarded | Same — positions discarded there too |
| Reference image's role | **Primary layout source** — everything's real position comes from here | Optional — used only for gap-filling or disputed placements |
| Main output | A complete new `background`/`seats` structure | Scoped, minimal diffs to specific sections |
| Biggest risk | Treating raw SVG positions as real, or drawing perfect circles instead of the true chair-icon radius pattern | Fabricating positions with no real reference, or duplicating existing shapes |

---

## Version & Status

**Created:** August 2026
**Source:** Reverse-engineered from the completed `REFERENCE_BUILD` (a completed reference) build — XML, raw SVG export, and finished SVG compared line-by-line against the map team's reference PDF
**Applies to:** New from-scratch PYO map builds across all venue/client families
**Status:** Active working reference — companion to `PYO_Seat_Maps` (editing skill)
