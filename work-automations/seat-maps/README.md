# Seat-Map Editing Workflow (XML + SVG) — Built with AI

A set of working procedures for editing and building interactive venue seat maps (SVG) against their XML inventory data, developed while using Claude as an operations partner.

**No client maps, XML files, or client data are included in this repository.**

## What's here
- `docs/PYO_Seat_Maps.skill.md` — the full editing playbook: tag-only edits, missing-seat audits, seat-order fixes, price-level splits, GA conversions, and map rebuilds.
- `docs/PYO_Build_From_Reference.md` — how to build a new map from a reference image using the XML and raw export as ground truth.

## Principles the workflow enforces
1. **Audit before and after every edit** — compare each section's seats to the XML, exactly.
2. **Scoped diffs only** — unrelated sections stay byte-identical.
3. **Preserve file structure and line endings.**
4. **Flag what can't be verified** instead of guessing.
5. **Confirm scope before destructive changes.**

## Verification checklist (automated)
Well-formed XML, no duplicate IDs, no stray line endings, per-section seat comparison to the XML, overlap check, and a rendered visual check.

## Tools
Python (lxml, shapely, cairosvg), Claude for analysis, editing and verification.
