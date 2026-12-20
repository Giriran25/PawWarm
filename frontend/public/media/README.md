# PAWWARM visual asset checklist

## Current state

- Prepared licensed photo layers integrated: **0 of 13**
- Licensed community-animal video integrated: **0 of 1**
- The app uses locally authored SVG/vector illustrations as an explicit fallback. They are not represented as the requested photo/video media.
- Do not use the unrelated falcon footage or monastery reference assets.

## Scroll-dive layers

Supply one independent, transparent PNG or WebP per layer. Keep a shared 16:9 canvas, a consistent camera and horizon, sRGB color, clean alpha edges, and no baked-in text. Recommended working canvas: 2688 × 1512 px. Each layer should include enough transparent bleed for parallax and zoom without exposing a hard edge.

| # | Suggested file | Scene layer |
|---|---|---|
| 01 | `01-sky.webp` | Winter sky, distant snow and ambient light |
| 02 | `02-distant-settlement.webp` | Distant neighborhood and rooftops |
| 03 | `03-side-shelters.webp` | Side shelters and outbuildings |
| 04 | `04-snow-path.webp` | Main snowfield and path |
| 05 | `05-main-shelter.webp` | Main shelter exterior |
| 06 | `06-snow-bands.webp` | Separate foreground snow/stair bands |
| 07 | `07-mid-pines.webp` | Mid-distance trees |
| 08 | `08-community-dogs.webp` | Community animals; keep each animal fully in frame |
| 09 | `09-left-pine.webp` | Left foreground pine |
| 10 | `10-right-pine.webp` | Right foreground pine |
| 11 | `11-warm-interior.webp` | Warm shelter interior visible through the entrance |
| 12 | `12-entrance-arch.webp` | Foreground entrance/arch with a clean transparent opening |
| 13 | `13-hanging-lights.webp` | Hanging lights or small winter banners |

Before integration, verify alpha, edges, relative scale, matching snow/light direction, and the full scene at the start, middle waypoint, and final zoom. Supply the creator/source, license or written permission, attribution requirements, and approval for every file.

## Community-animal video

Supply one locally stored, appropriately licensed, silent short video showing multiple community animals in a safe, calm winter-care context. Include a still poster from the same clip. The video must have permission for public web playback and must not depict the unrelated falcon reference subject. Add the clip and poster to this directory only after license and accessibility review; provide captions or equivalent descriptive text where needed.

## Fallback behavior

Until approved files are supplied, the landing/auth experience uses a locally authored animated vector illustration and the overview uses the labeled vector scene. Do not remove the fallback or claim the cinematic media is complete merely because the scroll choreography works.
