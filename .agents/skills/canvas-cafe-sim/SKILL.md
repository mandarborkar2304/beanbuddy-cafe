---
name: canvas-cafe-sim
description: Builds a self-contained single-file HTML5 Canvas + Tailwind CSS 2D cartoon café floor simulator with smooth avatar movement, pet greeter, and animated order delivery. Use when building or updating frontend UI files.
---

# 2D Café Floor Simulator Rules
1. Build a single self-contained `static/index.html` (using Tailwind CDN and vanilla HTML5 `<canvas>`) with zero npm build steps.
2. Render a cozy top-down/2.5D café floor: Entrance door, Espresso Bar/Counter, Kitchen Prep Station, 6 numbered Tables, and an animated Café Pet Mascot ("Mocha").
3. Animate avatars using `requestAnimationFrame` with linear interpolation (`lerp`) so customer avatars glide from the Door to their assigned Table, and the Pet/Runner glides from Counter to Table when an order reaches `DELIVERING`.
4. Render crisp floating speech bubbles above avatars whenever Gemini generates a greeting, order update, or table-match suggestion.
5. Poll `/api/floor-state` every 2 seconds to synchronize all active Cloud SQL avatars and order states across browser tabs.
