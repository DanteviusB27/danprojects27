# Pixel Tracking Workflow

A playbook and AI skill for adding advertising pixels to ticketing sites with Google Tag Manager.

## Problem
Pixel requests arrive in different formats, often with missing IDs or placeholder values. A small mistake means lost or wrong purchase data.

## What I built
A step-by-step workflow, written with Claude, that a teammate or an AI assistant can follow:

| Step | What happens |
|---|---|
| 1. Intake | List each pixel, ID and platform. Ask when something is incomplete. |
| 2. Triggers | Build page view and purchase triggers and compare them with a real event URL. |
| 3. Tags | Apply the platform template and pass revenue and order ID on purchases. |
| 4. Naming | Use one naming pattern so any tag can be traced to its request. |
| 5. Test and publish | Preview, publish, then confirm with the platform's helper tool. |
| 6. Troubleshoot | Work through invalid HTML, blank values, duplicate fires and tag conflicts. |

**Platforms covered include:** Meta, Google Ads, Floodlight, TikTok, Snapchat, The Trade Desk and others.

## Guardrails
- IDs are never guessed.
- A tag with a placeholder ID is never published.
- Every purchase tag is checked for a real value.

*No client containers, pixel IDs or internal details are included here.*
