---
title: Save-game technical model
source: https://github.com/nickbabcock/EU4.Savegame
category: meta
description: "Separates mod source, history initialization, runtime state, text/compressed saves, and serialized mod identifiers."
---

# Save-game technical model

Mod folders define content and initialization. A save serializes runtime campaign state after those systems run. Province and country history initialize a date; they are not the live state of an existing campaign.

Saves may be text or compressed and contain engine runtime data plus identifiers from the active mod set. Removing or renaming a religion, reform, modifier, province, country, target, or other serialized identifier can break semantic compatibility even when a new game loads.

Save parsers remain optional. EU4.Savegame and paradox-tools demonstrate object parsing and campaign analysis, but neither is current engine documentation. Before editing, back up the save, identify compression and game/mod versions, change the smallest field, and verify load and resave. Do not use save editing to conceal a mod-source defect.
