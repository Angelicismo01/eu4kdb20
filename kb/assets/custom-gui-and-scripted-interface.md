---
title: Custom GUI and scripted interface systems
source: https://github.com/cwtools/cwtools-eu4-config/blob/a85622d368bbb7afca938ed70fdd5eda44aec769/common/custom_gui.cwt
category: assets
description: "Connects and debugs custom GUI definitions across script, GUI layout, sprites, textures, localisation, variables, and event targets."
---

# Custom GUI and scripted interface systems

A custom interface is a cross-file system:

    common/custom_gui definition
    → interface GUI object and placement
    → interface GFX spriteType
    → GFX texture
    → trigger/effect or reusable script
    → variables and event targets
    → tooltip/localisation

The pinned schema defines custom_button, custom_text_box, custom_icon, custom_shield, and custom_window. Retrieve the exact entity before writing it. potential controls applicability in the host context; trigger controls availability or state; effect runs an action. Frame blocks and frame variables connect script state to sprite frames. A global event target or country-context object must exist before GUI code assumes it does.

## Build workflow

1. Choose the host window and inspect current vanilla names and dimensions.
2. Design a stable project prefix across script, GUI, sprites, textures, variables, targets, and localisation.
3. Implement the smallest script-side object and matching GUI control.
4. Add sprites and textures with verified paths, frame counts, and dimensions.
5. Localise every visible label and tooltip.
6. Add batch behavior only after the single action works.
7. Test hidden, disabled, missing-target, no-selection, observer, reload, resolution, and UI-scale states.

Quality of Life Interface Tools demonstrates large batch systems distributed across custom GUI, GUI layout, GFX, textures, customizable localisation, events, and reusable script. That is a useful pattern in its mod context, not universal syntax.

## Debugging order

Check launcher and error.log, schema, exact object-name linkage, host override compatibility, sprite name, texture path and case, frame bounds, localisation, current scope, and target or variable lifetime. If two mods replace the same vanilla GUI file, build an explicit compatibility patch.
