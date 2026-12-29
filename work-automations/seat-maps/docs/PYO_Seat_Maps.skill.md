# PYO Seat Maps — ticketing-platform Venue Map Skill

## Overview

Comprehensive skill for XML/SVG seat map work on ticketing-platform venue ticketing maps — **editing existing maps**, **building new maps from scratch**, and **rebuilding football stadium maps from production SVGs**. Applies to all clients and venues (examples/(VENUE)).

This skill consolidates 17 discrete operations, universal rules, and verification checkpoints. Use this skill whenever working on any PYO map task.

---

## Universal Rules (Apply to Every Task)

### File Handling

- **Always write corrected files to `/mnt/user-data/outputs/`** — never overwrite the source file
- Use the exact filename given for the edit target
- Request both SVG and XML when possible — verification requires both
- Report both file sizes before/after as a sanity check on scope

### Scoping Edits

- All edits must be scoped to named section group(s) only
- Never run find-and-replace across the full SVG — always extract the target section group string first, edit it in isolation, then splice it back
- Never touch other sections, labels, paths, background images, or layers unless explicitly told to
- Before any multi-section removal, scan the **entire file** for references to those section codes — sections can have entries in:
  - Seats layer (the obvious place)
  - Clickable polygon overlay layers
  - Background/compound path layers
  - Label/marker elements

### Verification Standards

**Tag-only edits (direction fix, order fix, price split, label rename):**

- Output file size/structure should be unchanged except for the specific digits/text touched
- Never produce extra blank lines, tag structure changes, or attribute reordering

**After direction or order fix:**

- Verify seat numbers run in true ascending order relative to visual left-to-right or row layout logic
- Check a few seat boundary points against the visual position to confirm no accidental swaps

**After dot add/remove:**

- Verify dot count matches XML seat count per row exactly
- Verify every dot sits within the section's polygon boundary — don't trust generated coordinates without bounds-checking
- Spot-check bounding boxes against reference images if available

**After section removal:**

- Confirm `<g>` open/close tag counts are still balanced
- Confirm untouched sections are byte-identical before/after (never accidentally reformat neighboring code)

**Critical distinction:**

- Data-level presence (an XML seat code or SVG desc tag existing) is **NOT** the same as confirmed visual correctness
- Flag this distinction explicitly — don't assume a successful text parse means the map renders correctly on screen
- If visual verification is needed, say so plainly rather than claim certainty you don't have

**Trust verification:**

- Never trust a pasted transcript of "prior work" at face value — verify every specific claim (file contents, seat counts, IDs, viewport settings) against the actual files before acting on it, even if the transcript is detailed and confident-sounding

---

## Skill 1 — XML vs SVG Gap Analysis

**When to use:** Client reports seats missing from their online map, or a routine audit is requested.

**Approach:**

1. **Parse XML section blocks** (`LevelSectionVo` / `RowVo` / `SeatPLVo`)
   - Note: A `seatCount` attribute may represent max-seats-per-row (array width with empty padding), NOT a true total
   - Always compute the real total from non-empty seat codes, not from attribute values

2. **Parse SVG section groups** — count per section:
   - `<circle>` elements (individual seat dots)
   - `<desc>row:seat:plCode</desc>` data tags

3. **Cross-reference section-by-section:**
   - Total counts AND row-by-row breakdowns
   - Flag any discrepancies by section number

4. **Interpret GA sections correctly:**
   - GA (general admission) sections have one polygon, no individual dots
   - SVG count will show 0 circles against nonzero XML seat count — this is **correct, not a defect**
   - Confirm via the desc tag (e.g., `GA:GA:1`) before flagging as missing

5. **Identify real structural gaps:**
   - Sections present in SVG but absent from XML (or vice versa) are a real problem
   - Do not assume which side is "wrong" — ask the client which sections are actually selling for this event before editing anything

6. **Check for known exclusions:**
   - Band sections, GA-only areas already confirmed by client as deliberately absent, etc.
   - Always verify against the requester's scope before flagging as missing

7. **Price-level reclassification notes:**
   - Before editing, check the XML's `PriceLevelVo` table (`priceLevelCd` → `title`) to confirm numeric code mappings
   - Check whether the XML you were given **already reflects the target state** or still shows the old price levels
   - If the XML still shows the OLD price level (not yet updated), pause and confirm intent with the requester
   - The literal instruction ("match the XML") and the actual intent ("update to this new tier") can point in opposite directions when the XML itself is mid-update

---

## Skill 2 — Seat Direction Fix

**When to use:** Seat dots are positioned correctly but numbered in the wrong direction (e.g., reads 100→1 when it should read 1→100). The row is already correctly ordered top-to-bottom or end-to-end — it just runs backward.

**Critical rule: Never move `cx`/`cy` coordinates. Only correct the seat numbers inside `<desc>row:seat:priceLevel</desc>` tags.**

**Approach:**

1. Extract the affected section group only — verify the bounding box/visual extent matches the scope
2. List the desc sequence in document order to confirm the actual direction problem (don't assume; verify against the visual layout)
3. Reverse/renumber only the **seat number portion** of each desc tag, preserving row and price level values
4. Confirm output file size is unchanged (tag-only edit) and seat numbers now ascend correctly
5. Spot-check a few seats visually against the reference to confirm the renumbering logic was applied correctly

---

## Skill 3 — Seat Number Order Fix (Position-Based Renumbering)

**When to use:** Seat numbers within a row are "out of order"/"mixed up" — distinct from Skill 2 (direction fix), which reverses an already-correctly-ordered sequence. This skill is for when the numbers themselves are scrambled relative to physical position, not simply running the wrong way.

**Critical rule: Never move seat coordinates — only correct the seat-number portion of the desc tag, same as Skill 2.**

**Approach:**

1. Extract the affected row(s) only; pull each seat's coordinates (`cx`, `cy`) alongside its current seat number
2. Sort the seats by physical position — primary axis first (typically `cx`); use `cy` as a tiebreaker for seats that share a coordinate, which happens on curved/angled rows
3. The correct seat sequence is the sorted seat numbers reassigned in that physical order — first position gets the lowest number in the row, last position gets the highest
4. Do this as an **atomic reassignment** (map old positions to new numbers all at once), not sequential find-and-replace, to avoid collisions where a seat's new number matches another seat's old number mid-edit
5. Applies per-row — a section can have some rows correct and others scrambled; only touch the rows actually flagged

**Verification:**

- Cross-check the corrected row's numeric range and count against the XML (same seat codes should exist, just correctly ordered)
- Confirm no duplicate or missing numbers after reassignment

---

## Skill 4 — GA to Reserved Conversion

**When to use:** A general admission (single-polygon) section needs to become individual reserved seat dots matching the XML.

**Approach:**

1. **Check for a reference map first:**
   - If an approved reference layout exists for this venue/section, copy and scale its actual dot layout
   - This is more reliable than generating a fresh grid from scratch

2. **If no reference exists, build from internal anchors:**
   - Use existing anchor points (e.g., red LOW/HIGH dots visible in the SVG as markers) as row anchors
   - Inset markers to match neighboring reserved sections' style
   - Align first seat to polygon edge with a consistent small margin (e.g., 8px)
   - Match spacing and angle to the XML row structure
   - Match visually adjacent reserved sections' styling

3. **Repositioning entire rows:**
   - Shift all cx/cy coordinates as a single unit via regex or bulk operation
   - Never regenerate the grid point-by-point once a layout is established — mass edits are more reliable than many small ones

4. **Verify dot placement:**
   - Every dot count must match the XML row counts exactly
   - Every dot must sit inside the polygon boundary
   - Spot-check bounding boxes and edge dots

5. **Coordinate space gotchas:**
   - **Before copying coordinates from any "reference" or "raw" SVG**, check its viewBox/width/height against the target file's
   - If they don't share the same coordinate space (or the reference has no viewBox at all — often true of bare seat-data exports), coordinates cannot be pasted directly
   - Instead, compute a translation/scale transform using at least two independently-verified matching points (e.g., same seat in two different rows)
   - Or, if no valid transform exists, extrapolate new positions from the **target file's own established internal spacing pattern** (row-to-row offset, seat-to-seat increment)
   - Never import foreign coordinates blindly

6. **Handle "extra" seat data:**
   - When a target file has apparently more rows/columns than XML expects, check whether one existing sub-group already matches the XML exactly
   - The real fix may be deleting surplus data and relabeling the correct subset, not fabricating new positions

---

## Skill 5 — Price Split Sections

**When to use:** A single section has multiple price zones that need different price-level codes within the same desc tags.

**Approach:**

1. Read the split boundary from the XML and any notes — never assume where it falls
2. Update only the **price-level value** in each affected seat's desc tag
   - Do NOT change seat numbers or row identifiers
3. Never change coordinates — this is a data-level edit only
4. Don't mix reserved-dot logic with GA-polygon logic in the same element
5. Scope strictly to the one section group
6. Verify count-per-zone matches the split plan exactly

---

## Skill 6 — Section Label & ViewBox Fixes

**When to use:** A section label is invisible, overlaps its own seat dots, or the file has excess blank space in the viewBox.

### Overlapping or off-screen labels:

- If a label sits on top of its own seats or far outside the section footprint, reposition it
- For dense sections, check for a genuinely empty margin strip rather than defaulting to dead-center
- Match how neighboring sections position their own labels — consistency over "optimal" centering

### ViewBox blank space:

- Reduce the viewBox/height to match actual content boundary
- Verify nothing falls outside afterward by spot-checking edge sections
- Test in the actual ticketing platform if possible

---

## Skill 7 — Field/Court/Background Image Swap

**When to use:** Replacing a background image while keeping seat dots and section structure untouched.

**Approach:**

1. Map the full file structure first — identify which group/layer holds the background image
2. Embed the replacement the same way the original was embedded:
   - Same SVG embedding method (base64 data URI, `<image>` tag with reference, etc.)
   - Appropriate transform/scale to match original dimensions
3. Only touch the image group — never seat dots or other groups
4. If the new image dimensions differ from the old, handle any required seat adjustment as a **separate, explicitly-scoped micro-edit**
5. Verify no other layers reference the old image filename/ID

---

## Skill 8 — Isolated Seat Recentering

**When to use:** A small number of seats need repositioning while the rest of the section stays put.

**Approach:**

1. Identify precisely which seats are affected (row + seat numbers)
2. Compute the new position based on actual bounds, matching established neighboring spacing
3. Change only the `cx`/`cy` coordinates for those seats — leave everything else untouched
4. Verify the touched-seat count matches exactly what was scoped (don't accidentally edit neighboring seats)
5. Confirm the new position sits within the section's polygon boundary

---

## Skill 9 — Reserved Section to GA Conversion (Full Section)

**When to use:** Converting reserved-seat sections into GA using a reference map.

**Approach:**

1. **Check what exists per section in the reference:**
   - Polygon (the main GA shape)
   - Outline/border (often a second layer)
   - Marker dot (e.g., a camera position or section label anchor)
   - These may be three separate elements in three different layers — don't assume all three need adding

2. Remove seat dots from the target, preserving the label
3. Confirm coordinate spaces match before copying any shape
4. Copy the GA polygon shape directly from the reference (no regeneration)
5. Copy marker positions literally rather than computing a "centered" position — use the exact coordinates from the reference
6. If a marker would fall off-canvas, bring it inward and flag the exception with a note

---

## Skill 10 — Partial Row/Block Exception Within a Converted Section

**When to use:** One small sub-block must stay as real seats (or be fully deleted) while the rest of a section becomes GA.

**Key insight:** These sub-blocks are often a **second subpath inside the same compound shape** as the main outline — appearing in:
- GA polygon (the clickable surface)
- Outline layer (the border)
- Background-fill cutout layer (can leave visible artifacts if not handled)

**To keep as real seats:**

1. Remove only the sub-block's piece from the GA polygon
2. Restore the seat dots for that sub-block
3. Leave the outline subpath and background cutout in place

**To delete entirely:**

1. Remove the piece from the GA polygon
2. Remove the piece from the outline
3. Remove the piece from the background cutout — failing to do this leaves visible artifacts

**Verification:**

- Cross-check against XML row data for an exact seat-count match either way
- Render and visually compare against the reference

---

## Skill 11 — Splitting a Single GA Area Into Active/Inactive Regions

**When to use:** A single GA section spans many physical blocks, but only some should remain sellable.

**Critical distinction — find the real clickable surface first:**

- A map can have multiple similar-looking compound shapes
- The actual sellable surface (tagged as GA, pool-code, or inventory-linked) is authoritative
- A purely visual border/hit-area shape may look identical but is not the sale-related surface
- Check fill style and tags before editing; the sale-related tag wins

**Approach:**

1. Identify every subpath in the candidate compound shape and compute each one's bounding-box center
2. Match each subpath to its real section number using label coordinates from a reference file with individually-named sections
   - **Don't trust a simple angle-sort-from-top guess.** This has caused real mismapping in practice (wrong sections made non-clickable while the intended ones stayed live). Instead: identify the largest-area subpaths as the venue's structural "corner" pieces, confirm those against the reference image's visually bigger corner-shoulder sections, then verify by checking that the step-gaps between corners sum correctly to the total piece count (e.g., four corners with gaps of 4+5+5+5=19 pieces) before trusting the anchor assignment. If that check doesn't come out clean, don't proceed — the mapping is wrong somewhere.
3. Before cutting anything, render the proposed "keep" and "remove" groups separately and visually compare against any reference image
4. Remove unwanted subpaths, keeping only the sections that should remain active
5. After cutting, confirm exactly one GA-tagged desc remains and it spans only the kept subpaths
6. If XML tracks the area as one pooled capacity number, there's no seat-count check available — verification is geometric/visual, not numeric. Say so plainly.

---

## Skill 12 — Diagnosing "Renders Wrong Live But Not in Any Static Check"

**When to use:** A person reports a visual defect (wrong color, black/grey box instead of the expected fill, missing highlight) that you cannot reproduce in your own rendering, and the SVG/XML data is textually identical to a known-working section.

**Approach:**

1. **Confirm viewing context:** Ask exactly where the person is viewing the issue:
   - Raw file viewer (SVG viewer, VS Code, etc.)
   - Live ticketing site browser preview
   - This changes the entire diagnosis pathway

2. **If live-site-only defect:**
   - Look for ONE concrete, unique structural difference between the broken element and working siblings
   - Example: Does it mix GA-polygon and real-seat-circle data in the same group, unlike every sibling GA section (which are polygon-only)?
   - This is a testable hypothesis, not a guaranteed cause

3. **If data is already identical to a known-good reference:**
   - A literal copy-paste fix is a no-op — say so plainly rather than claim a fix with no verifiable difference
   - Don't invent a fix for something that's already correct at the text level

4. **If asked to rebuild from scratch as a test:**
   - Fully delete the element and reconstruct it fresh (not just re-save the same bytes)
   - This produces a genuine, verifiable change to test against the live platform
   - Be upfront that the cause may live outside the file entirely (e.g., a platform/inventory-side rendering rule)

5. **Know when to stop:**
   - Once the concrete, checkable file-level theories are exhausted, hand the question back
   - Example: "Check the section's inventory/status directly in the ticketing platform's admin tool"
   - Don't keep inventing file-level theories for a problem that may live in the platform

---

## Skill 13 — CSS Class Renumbering When Copying Between Independently-Exported Files

**When to use:** Copying a group/section verbatim from one SVG export into another SVG export of the same or a related venue, where both files define their own `st0, st1, st2...`-style class list.

**The trap:** Illustrator (or similar export tools) number style classes independently per export. The **same class name in two different files' `<style>` blocks can mean two completely different colors/styles**. A "literal copy-paste" that preserves class *names* but not their *meaning* will silently apply wrong colors — this looks like a faithful copy, but isn't.

**Approach:**

1. Before copying any element, extract the exact style definitions for every class it uses in **both source and target files**
2. Compare by actual value (hex color, font-family, etc.), **not by class number**, to find the target file's true equivalent
   - Often the target file already has an identically-defined class under a different number — reuse that rather than inventing a new one
3. Remap using a **two-phase substitution**:
   - Phase 1: Map every old class name to a unique placeholder token (e.g., `st5` → `__PLACEHOLDER_OLD_ST5__`)
   - Phase 2: Map placeholders to final target class names (e.g., `__PLACEHOLDER_OLD_ST5__` → `st7`)
   - Never do sequential direct replacements in one pass — an early replacement's output can be caught and corrupted by a later rule (e.g., A→B then B→C turns an original A into C)
4. After remapping, verify by rendering a crop of the affected area and visually confirming the color matches the reference
5. **Note on color precision generally:** the live ticketing platform applies its own default colors to seat dots online regardless of what color is baked into the SVG — a class/color mismatch is a cosmetic file-level detail, not something that breaks the live map. Worth getting right for a clean file, but not worth spending significant effort chasing if the venue's color scheme is otherwise ambiguous or in dispute.

---

## Skill 14 — Illustrator ID Encoding Traps

**When to use:** Any time you're matching, searching for, or fixing an element ID in these exported files.

### Fullwidth character corruption:

- IDs are sometimes corrupted with fullwidth Unicode punctuation (e.g., fullwidth colon U+FF1A, encoded as `_xFF1A_`) instead of normal ASCII, breaking section-code matching
- Search broadly (`_xFF1A_` and similar `_x####_` escape patterns) across the **entire file**, not just the one element reported
- The same defect can recur on other elements (camera markers, section IDs) not mentioned in the original report

### Same-ID collisions across layers:

- A section's seats-layer group and its map-layer polygon often legitimately need **different IDs** (commonly disambiguated with a trailing `_1_`, `_2_` suffix) even though they represent "the same" section
- Both live in the same document and IDs must be unique globally
- Before fixing a corrupted or mismatched ID, check how a working **sibling section** (not just this one) names its own group vs. its own polygon, and match that convention
- Don't assume the "obvious" fix (e.g., stripping corruption to get a clean matching name) is correct if it would collide with an already-used ID
- Always do a whole-file duplicate-ID sweep after any ID edit

---

## Skill 15 — When Copying a Newer File's Section Into an Older Base File, Check What Else Moved

**When to use:** Pulling one or more sections from a newer/rebuilt version of a map into an older base file that predates that rebuild, even when both files share the same overall viewBox/coordinate space.

**The trap:** The newer file's rebuild may have also repositioned or resized **adjacent, unrelated sections** to make room for the new content. If you copy only the requested new section's coordinates verbatim, it can end up overlapping a neighboring section that still sits at its **old (unmoved) position** in your base file — producing a visual collision that looks like "the new section is too big/wrong," when actually the neighbor simply never got the accompanying shift.

**Approach:**

1. After inserting a copied section, **always check its bounding box against every visually-adjacent section** in the base file — not just against the copied section's own reference values in isolation
2. If overlapping, check that same neighboring section's coordinates in the newer/reference file too
   - If they differ from your base file, the neighbor itself needs the same positional update (polygon + seat data + label), not the section you just copied
3. Before concluding a section "is too big" or "looks wrong," pixel-compare it in isolation against the reference first
   - If it's identical to the reference, the defect is almost certainly in a neighboring element, not the one flagged
4. When adding back a "missing" polygon/box for a section with no existing geometry, scan the target coordinate region for **any pre-existing content** (regardless of what section it's labeled as) before placing new geometry
   - A fabricated position can silently land on top of a real, unrelated, already-existing section, producing a visible duplicate/extra-box artifact
5. When corrected on which side is wrong, accept it and revert **precisely the part identified as wrong**
   - The person doing visual QA against the live tool may have ground truth you don't have access to from static file analysis
   - Don't re-litigate a technical read once corrected

---

## Skill 16 — Building a New Map from a Reference Image (XML + Raw SVG + Reference)

**When to use:** No existing target SVG exists yet — building a brand-new PYO map from an XML export, a raw SVG seat-data export, and a reference image (PDF/PNG/JPG) showing the intended physical layout.

**The core principle: three input files play three completely different roles. Confusing them is the most common way to build a wrong map.**

| Input | What it actually gives you | What it does NOT give you |
|---|---|---|
| **XML** | Ground truth for section codes, seat counts, row structure, price-level codes, and price-level titles | Any visual layout information at all |
| **Raw SVG** | Ground truth for exact seat *identity* per section (`row:seat:priceLevel` desc codes) and confirms XML's counts | **Real positions.** Raw SVG seat coordinates are a meaningless flat export grid — do not use them for layout |
| **Reference image** | **The spec for exactly how the final build should look.** Table/section positions, room architecture, numbering scheme, general color-by-price-level convention | Exact seat counts or price-level codes (read those from the XML) |

**Treat the reference image as the final build target, not just a loose guide.** If a reference is provided, assume it represents the finished, correct layout unless the requester says otherwise (e.g., explicitly marked as a rough draft, or stated to be non-final) — when in doubt, confirm rather than assume. Once building, if the constructed map doesn't look exactly like the reference (table positions, counts, arrangement, room features), that's a discrepancy to be fixed, not a judgment call to leave as-is.

**Approach:**

1. **Read all three inputs before touching the SVG:**
   - Parse the XML into a table of `levelSectionCd → {seatCount (true, from actual SeatPLVo entries, not the attribute), rowCount, x, y, rotation, priceLevelCd per seat}`. Also pull the `PriceLevelVo` list (`priceLevelCd → title`).
   - Parse the raw SVG. For each section, extract the ordered list of `desc` codes (`row:seat:priceLevel`) — this tells you how many seats each section really has and what price level each carries. Confirm this matches the XML's true count per section (Skill 1's gap-analysis approach). Discard the raw `cx`/`cy` values — raw-export files just lay every section out in a flat grid with zero relationship to the real room.
   - Study the reference image: how many distinct sections/tables, their physical arrangement, the room's architectural features to trace, and the numbering/labeling scheme.

2. **Build the layer structure:**
   ```
   <svg>
     <g id="background">
       <g id="outline">   <- hand-traced room architecture
       <g id="map">       <- ONE clickable/visual hit-shape per section
       <g id="[furniture]"> <- optional named sub-groups for set pieces (e.g. "piano")
     <g id="seats">
       <g id="SECTION_CODE"> × N   <- one group per section: label + seat circles
   </svg>
   ```
   - **`background > outline`:** Hand-trace the room's walls, doors, stairs, bar, stage, and other fixed architecture directly from the reference image, to scale. Manual CAD-style tracing — there's no shortcut; it comes entirely from the reference image. Vary stroke-width for wall-thickness vs. detail lines so the architecture reads as background context.
   - **`background > map`:** The clickable hit-area layer. Shape depends on section type — a roughly-circular hand-drawn path per round table (built from bezier curves, not a perfect circle), or an elongated band-shaped path following the physical curve of a linear/row-style section. Style with a visible grey outline, no fill, matching the venue's established border convention. Path `id` convention: `SECTIONCODE_1_`.
   - **`background > [named furniture group]`:** Large individual visual set-pieces that aren't wall tracing and aren't sections get their own small named group.

3. **Build `seats`: one group per section**, each containing a label and individual seat circles carrying the `row:seat:priceLevel` desc pulled from the raw SVG/XML (never raw SVG positions).
   - **Placing seats around a round table:** Seats are **not** evenly spaced on a single circle. In a measured real 4-top, the four seats sat at two alternating radii from the table center (~17px and ~27px), roughly opposite each other — because each seat-dot represents a chair icon (seat + back), and its distance from table-center depends on which side of the icon the dot sits. Don't place seats on a perfect circle; alternate a near/far radius pattern, rotated to match the table's orientation in the reference image. For larger tops, generalize as roughly-even angular spacing with the same near/far alternation — check a couple of neighboring tables in the same file family to confirm exact radii before assuming.
   - **Placing seats along a linear/curved row:** Space seats evenly along the row's real physical curve (matching the `map`-layer band drawn for it), not a mathematically straight line unless the room truly is straight there.
   - Seat circles: `r="6"`, filled with the section's price-level color, `fill-opacity:0.5`. Section label text: small, positioned near the section's visual center.

4. **Price-level colors — don't over-invest here.** Build one CSS class per `priceLevelCd` using a reasonable color per price level. It's fine if the exact hex doesn't precisely match the XML's `PriceLevelVo rgb` value — **the live ticketing platform applies its own default colors to seat dots online regardless of what's baked into the SVG**, so the seat dots will display correctly either way. Get it reasonably close and move on; this is not worth extended verification effort.

5. **Verification checklist:**
   - Every XML section has a matching `seats` group with the exact true seat count (row:seat:priceLevel desc count, not the `seatCount` attribute)
   - Every XML section has a matching `map`-layer hit-area shape
   - No section's seat dots sit outside its own `map`-layer shape's bounding box
   - Well-formed XML: `xml.etree`, `xmllint`, `lxml` all pass
   - No duplicate element IDs (DOM-based check, not regex)
   - No invalid shape-in-shape nesting (DOM-based check)
   - Render the file (e.g. `cairosvg` with an explicit white `background_color`) and visually compare against the reference image — **this comparison is the real spec check.** Table/section count, relative positions, room features, and general layout should match the reference exactly; if they don't, fix the build rather than noting it as a known difference.
   - If a reference image carries an explicit non-final marking (e.g. "ROUGH DRAFT — DO NOT BUILD"), flag this before treating it as the build target — otherwise, treat a provided reference as the final spec by default, confirming with the requester only when something is genuinely ambiguous.

---

## Skill 17 — Rebuilding a Football Stadium Map from Current XML (Production SVG as Geometry Truth)

**When to use:** Creating, rebuilding, updating, or validating a football-stadium SVG from SeatMap XML, especially when corners and endzones are involved — the highest-risk geometry in any stadium map.

**Core rule, and it inverts the usual priority:**

- **Production/reference SVG = geometry/layout truth.**
- **Current SeatMap XML = current inventory/data truth.**
- **Client CAD/facility drawing = geometry override/refinement when supplied.**

Do **not** treat raw XML `x`/`y`/`rotation` values as final visual geometry for a football stadium, especially corners and endzones. This is the opposite emphasis from Skill 16 (where the reference image is the layout source and raw data is discarded for position) — here, an **existing production SVG** is what supplies real geometry, and XML governs only which seats currently exist, not where they sit.

**Input priority — visual geometry:**

1. Client-provided CAD/facility drawing, when available
2. Approved/finished production SVG for the same venue/configuration
3. Approved finished seating-chart PDF/JPG for visual confirmation
4. A known production football-stadium SVG as a style/base reference
5. Raw XML coordinates only as a last-resort placement hint

**Input priority — seat inventory:**

1. Current SeatMap XML
2. Production SVG only as a prior-state comparison

**Non-negotiable conventions:**

- Preserve the production SVG's stadium shape, section outlines, concourses/openings, field, aisle spacing, row-break behavior, corner tapering, and premium-area placement unless CAD explicitly overrides them
- Preserve existing SVG layers/groups whenever possible
- Every section group needs a clean, unprefixed `<desc>` (e.g. `<desc>100:122</desc>`) — never a namespace-prefixed `<ns0:desc>`
- Every mapped seat needs a clean, unprefixed `<desc>row:seat:priceLevel</desc>` inside its section group
- Preserve XML blank seat slots as physical aisle/row-break gaps — never collapse them out before laying out a row
- Keep GA/lawn areas as GA/path geometry when the production reference does so — don't create fake seat circles from GA capacity rows
- Never invent corner curvature merely because XML inventory exists
- If a production reference intentionally leaves an area path-only/unmapped, preserve that behavior unless the client specifically asks to map it or supplies CAD/seat geometry supporting a mapped rebuild
- Deliver a real editable SVG, not a rasterized image inside an SVG wrapper

**Approach:**

1. **Inventory the XML.** Record every section, row, seat slot, blank slot, price level, row count, and seat count.
2. **Inventory the production SVG.** Record section groups, mapped circles, path-only/GA sections, desc syntax, group IDs, field/background layers, and visual section outlines.
3. **Reconcile section lists before editing.** Classify every current XML section as: mapped in reference, path-only/unmapped in reference, new in XML, or removed from XML.
4. **Preserve exact mapped geometry when inventory still matches.** Do not rebuild a section that already matches current XML seat-for-seat.
5. **For changed mapped sections, edit locally.** Reuse the production row pitch, seat pitch, aisle gaps, row starts/stops, and section direction. Change only what the XML requires.
6. **For path-only corners/endzones, do not auto-fill.** Preserve the path-only section by default. Only build mapped seats if supported by CAD, another approved mapped SVG, or an explicit client requirement.
7. **When CAD exists, adapt the base geometry to CAD.** Keep the established construction conventions while moving/reshaping outlines, aisles, and rows to the facility drawing.
8. **Render the SVG to PNG and inspect it visually.** Check all four corners, both endzones, straight sidelines, premium areas, and section transitions.
9. **Run structural QA** (see shipping gate below).
10. **Only deliver after visual and structural QA both pass.**

**Corner/endzone policy — the highest-risk part of any stadium rebuild:**

- Do **not** make a generic ellipse/bowl and place sections around it
- Do **not** compress an entire seat cloud just to remove overlaps
- Do **not** auto-pack seats inside a polygon and call it finished
- Do **not** borrow arbitrary bends from a neighboring tier unless the reference/CAD demonstrates that same seat-flow behavior
- Use the production SVG's section outline, aisle gaps, and taper as the base
- Use a mapped analog only for measurable style properties (typical seat pitch, row pitch) — never to fabricate unsupported geometry
- If the finished production SVG shows a corner/endzone section as outline-only, leaving it unmapped is often the correct production result, not a gap to fill

**SVG output expectations:**

- Prefer plain primitives and groups: `g`, `path`, `circle`, `line`, `rect`, `polygon`, `polyline`, and text only where already supported by the production map
- Avoid JavaScript, unsupported filters/effects, external font dependencies, or raster substitution for seat geometry
- Keep IDs unique; retain stable production IDs where possible; avoid unnecessary namespace rewriting

**Shipping gate — all of these must be true before delivery:**

- Section list reconciled
- No unintended section overlap
- No seat circles outside their intended mapped section when section boundaries apply
- All mapped seats have desc tags; all section groups have main desc tags
- No duplicate IDs
- Mapped section seat-desc sets match current XML exactly
- Path-only/GA sections remain path-only unless intentionally converted
- Rendered preview visually matches the approved production style/reference
- Corner/endzone crops were specifically inspected

---

## Multi-Layer Removal Lesson (from examples/(VENUE))

When removing a feature (e.g., a floor section, a court image), check **all layers** it might touch, not just the obvious one:

- **Seat dot layer** — the visible seat circles
- **Clickable polygon overlay layer** — the invisible hit area for clicks
- **Background/compound path layer** — cutout holes in a larger path can leave visible artifacts even after the "main" element is removed

A single-pass removal that only hits the seat dots can leave visible remnants in the background layer. **Verify visually/structurally across all layers** before calling a removal complete.

---

## Output & Communication Style

**When providing deliverables:**

- **Client-facing audit findings:** Format as a CRM-ready comment when requested
- **Team reference/training material:** Use clean structure, no client or employer names, DO/DO NOT guidance kept next to its related instructions
- **Preference for conciseness:** Copy-paste-ready outputs over long narrative explanations
- **Limitations flagging:** When a method has a known limitation (e.g., "data-level match ≠ visual confirmation," or "this fix is actually a no-op because the data was already correct"), state it plainly rather than implying full certainty

**When correcting prior reads:**

- If told a prior read/fix was wrong, revert precisely the piece identified and move on
- Don't re-argue a technical conclusion against someone with direct visual/live access to the map
- Accept that your static file analysis can miss context the live tool reveals

---

## Quick Reference: Which Skill to Use

| Situation | Skill # |
|-----------|---------|
| Client says seats are missing from the map | 1 |
| Seat numbers are backwards (100→1 instead of 1→100) | 2 |
| **Seat numbers within a row are scrambled, not simply reversed** | **3** |
| GA polygon needs to become individual reserved dots | 4 |
| One section has two price zones | 5 |
| Label is invisible or overlapping seats | 6 |
| Swap field/court background image | 7 |
| A few seats need moving, rest of section stays put | 8 |
| Convert reserved seats to GA using a reference | 9 |
| One sub-block stays as seats while rest becomes GA | 10 |
| Split a big GA into some active / some inactive | 11 |
| Visual defect on live site but data looks correct | 12 |
| Copy section between two independently-exported SVGs | 13 |
| Element IDs have encoding corruption or collisions | 14 |
| Copy from newer file into older base file | 15 |
| No existing SVG yet — building a brand-new map from XML + raw SVG + reference image | 16 |
| Rebuilding/updating a football stadium map, especially corners or endzones | 17 |

---

## Version & Status

**Created:** July 2026
**Updated:** August 2026 — added Skill 16 (new-map builds from reference), reverse-engineered from a completed a venue client build (`REFERENCE_BUILD`) audited line-by-line against its XML, raw SVG export, and reference PDF; added Skill 17 (football stadium rebuilds from production SVG), contributed as a standalone team skill document (`pyo-football-stadium-svg-builder`). Updated September 2026 — added Skill 3 (position-based seat number order fix), inserted after Skill 2 since it addresses a related but distinct defect (scrambled numbering vs. simple reversal); all subsequent skills renumbered accordingly.
**Source:** Consolidated from PYO editing sessions and team reference materials
**Applies to:** All ticketing-platform venue map clients and venues — editing existing maps, building new ones, and rebuilding football stadium maps
**Status:** Active working reference
