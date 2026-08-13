---
title: Mission tree design intelligence
source: https://eu4.paradoxwikis.com/Mission_modding
category: mechanics
description: "Designs EU4 mission trees as intentional narrative graphs with readable geometry, meaningful progression, strong milestones, and topology validation."
---

# Mission tree design intelligence

This guide supplements [Mission modding](mission-modding.md). That article documents the script format; this guide explains how to turn valid script into a professional mission tree. Its design recommendations are an EU4-KB synthesis informed by high-quality vanilla/DLC layouts and locally indexed overhaul mods. They are not new engine syntax.

The central rule is simple: **a mission tree is a designed graph, not a spreadsheet**. Missions are nodes, `required_missions` creates directed edges, and `slot` plus `position` place those nodes on a visible grid. Narrative, mechanics, progression, and geometry should reinforce one another.

## Technical model

Mission files live under `missions/`. A mission series selects a column with `slot`; each mission selects a row with `position`. The default interface has five horizontal slots. More columns require a compatible change to `countrymissionsview.gui`, specifically the documented `max_slots_horizontal` setting. Rows scroll vertically.

```text
realm_diplomacy = {
    slot = 2
    generic = no
    ai = yes
    has_country_shield = yes

    potential = {
        tag = ABC
    }

    abc_secure_allies = {
        icon = mission_alliances
        position = 1
        trigger = {
            num_of_allies = 2
        }
        effect = {
            add_prestige = 10
        }
    }

    abc_lead_the_league = {
        icon = mission_cannons_firing
        position = 3
        required_missions = {
            abc_secure_allies
        }
        trigger = {
            # Country-scope completion requirements.
        }
        effect = {
            # Country-scope rewards.
        }
    }
}
```

Use the exact documented fields and scopes:

- `slot` is the mission-series column. In the default UI, 1 is leftmost and 5 is rightmost.
- `position` is the row, with 1 at the top. An omitted position is implicit and depends on script/load/override order, so deliberate layouts should normally use explicit positions.
- `required_missions = { ... }` lists prerequisite mission identifiers. Each prerequisite draws a directed dependency toward the child.
- `potential_on_load` controls whether the series loads; `potential` controls when it applies to a country. Re-evaluation through `swap_non_generic_missions = yes` is documented, but should only be used as part of a verified switching design.
- `trigger` and `effect` execute in country scope. Validate nested scope transitions before implementation.
- `provinces_to_highlight` is optional and uses the documented province-highlighting context.
- `icon` names a mission sprite. Custom sprites belong in a `.gfx` definition such as `countrymissionsview.gfx`, with the texture in `gfx/interface/missions/`.
- Localise every mission with `<mission>_title` and `<mission>_desc` in a UTF-8-BOM localisation file.

Do not assume that drawing two attractive alternative paths makes them mechanically exclusive. The prerequisite graph controls availability, not path locking. If the design requires a true choice, verify a target-version-supported implementation using documented triggers/effects, flags/events, or separately gated mission series. The visual layout must communicate the choice, while the script must enforce it.

## From coordinates to the visible tree

Treat `(slot, position)` as `(x, y)` on a grid:

```text
slot 1      slot 2      slot 3      slot 4      slot 5
  A                       B                       C       position 1
  |                       |                       |
  A2----------.           B2          .----------C2      position 3
               `----------M----------'                   position 5
                          |
                       CAPSTONE                            position 7
```

The series determines the horizontal lane, while mission positions determine vertical pacing. Prerequisites turn the coordinates into visible connectors. A technically valid dependency can still be visually poor if it crosses other connectors, runs upward, passes through a node, or leaps across half the tree.

Plan coordinates and edges together. Never finish the prerequisite logic and only then scatter positions around it.

## Narrative-first workflow

Before writing EU4 script, create a compact design brief in this order:

```text
National narrative
↓
Major campaign arcs
↓
Mission branches
↓
Major milestones
↓
Branch convergence/divergence
↓
Visual topology
↓
Mission requirements/rewards
↓
EU4 implementation
↓
Topology validation
↓
Visual/layout refinement
```

### 1. National narrative

Write one paragraph defining the country's historical situation, central fantasy, pressure, plausible ambitions, and alternative-history ceiling. This establishes what the tree is about and what it should not contain.

### 2. Major campaign arcs

Choose a small number of distinct arcs, such as:

- political consolidation and government;
- military security and expansion;
- economic development and trade;
- diplomacy, subjects, and alliances;
- religion and legitimacy;
- culture, identity, and institutions;
- colonisation and naval projection;
- a clearly signposted alternative-history path.

An arc is not merely a colour category. It should pose a question, develop through play, and reach a payoff.

### 3. Branches and milestones

Break each arc into missions with distinct jobs: opening direction, escalation, regional objective, systemic transformation, crisis, or payoff. Mark major milestones before adding smaller steps. Milestones should occupy visual anchor positions and grant rewards proportionate to the work required.

### 4. Convergence and divergence

Use divergence when the campaign genuinely opens into parallel objectives or choices. Use convergence when completing several arcs logically unlocks a larger transformation. For example, regional military, diplomatic, and internal-political branches can physically converge into `Unify the Realm`; that mission can then diverge into imperial, diplomatic-hegemon, and cultural-integration ambitions.

Convergence is strongest when every incoming branch contributes a different capability or chapter. Rejoining two nearly identical one-mission detours is usually visual noise.

### 5. Visual topology

Sketch the tree in ASCII, graph paper, or a small coordinate table before scripting. Record each mission's intended branch, slot, position, prerequisites, and narrative role.

```text
     A       B
     │       │
   A2│       │B2
     └───┬───┘
         C
       ┌─┴─┐
       D   E
       │   │
       D2  E2
        \ /
         F
         │
      CAPSTONE
```

This is an example vocabulary, not a universal template. Geometry must reflect the country. A fractured realm may begin wide and converge inward; a centralising monarchy may begin narrow and expand; a maritime state may keep trade and naval arcs interwoven; a contested succession may split early into alternatives and reconnect only after the settlement.

## Geometry principles

### Symmetry and intentional asymmetry

Symmetry communicates equal paths, stability, or coordinated fronts. Intentional asymmetry communicates historical imbalance, a dominant arc, risk, or an optional detour. Accidental asymmetry looks like a spacing mistake. If one branch is much longer, denser, or more rewarding than another, the narrative should explain why and the visual hierarchy should make that intent obvious.

### Expansion, convergence, split, and reconnection

Use shapes as meaning:

- a widening fork signals new strategic freedom;
- parallel lanes signal concurrent campaigns;
- converging lines signal synthesis or a major national milestone;
- a narrow waist signals a required transformation or crisis;
- a second split after convergence signals a new phase;
- a final convergence makes a capstone feel earned.

Do not add connectors merely to create a decorative shape. Every edge must express a real prerequisite relationship.

### Spacing

Use one-row adjacency for tightly related sequential steps. Add a row when a chapter change, major escalation, or cross-branch connector needs breathing room. Keep horizontally related missions on comparable rows where possible. Whitespace can separate sections, but large unexplained holes make the tree look unfinished.

Prefer compact, readable connectors over long diagonal leaps. Avoid prerequisite lines that cross, run upward, pass through icons, or form tangled bundles. If several edges need to travel to one node, introduce a meaningful convergence milestone rather than drawing spaghetti into a distant capstone.

### Sections and visual language

Give political, military, economic, religious, diplomatic, colonial, cultural, and alternative-history branches recognizable territories in the tree. Separation can come from lanes, spacing, icons, milestone placement, and dependency patterns. Do not rigidly reserve one column per category if that produces five boring vertical lists; allow branches to bend and interact when the narrative does.

### Visual anchors and capstones

Major milestones should be easy to find at a glance. Place them at convergence points, at a central axis, or after deliberate whitespace. Capstones gain prominence when multiple substantial arcs converge into them. A capstone at the bottom of an unrelated straight column is not automatically important.

## Progression and gameplay quality

### Early, middle, and late game

The top of the tree should respond to the starting situation and teach the country's immediate priorities. Middle missions should expand systems, territory, diplomacy, or identity. Late missions should deliver transformations and ambitions that require mature state capacity. Do not put a world-conquest-scale requirement beside a basic starting reform simply because both fit the same category.

Use expected player time and opportunity, not only raw difficulty, to pace rows. Parallel early objectives can reduce dead time. Convergences can prevent a player from rushing the late fantasy through only one narrow mechanic.

### Requirements

Every requirement should test the behavior the mission claims to represent. Prefer readable objectives that the player can deliberately pursue. Avoid repeated copies of “own X provinces,” “have Y development,” or `always = yes` unless repetition is a deliberate rhythm. Requirements should vary through territorial, diplomatic, economic, institutional, military, religious, cultural, or event-driven play as appropriate to the arc.

Avoid hidden gotchas, requirements dependent on unavailable DLC without correct gating, and goals that can become permanently impossible without a designed alternative. Use `provinces_to_highlight` when it materially helps the player understand a geographical objective.

### Rewards

Match rewards to the mission's story, difficulty, timing, and branch. Use rewards to change how the campaign plays, unlock the next chapter, create new decisions/events/modifiers, or commemorate a real milestone. Repeated small prestige, mana, claims, or generic modifiers make a long tree feel like filler.

Temporary power is useful for momentum; permanent power should be rarer and earned. Check stacking, subject interactions, AI access, alternate tags, and repeated-trigger abuse. A mission should not exist solely to deliver a reward that belongs in a neighboring milestone.

### Filler test

For every mission, answer:

1. What narrative or mechanical job does it perform?
2. Why is it separate from its predecessor and successor?
3. Does the requirement produce interesting play?
4. Is the reward worth noticing at this stage?
5. Does its graph position communicate its role?

If two or more answers are weak, merge, redesign, or remove the mission.

## Alternative and mutually exclusive paths

Alternative paths should be visually legible before the player reads every tooltip. Split them around a clear choice or historical break, keep their internal geometry coherent, and reconnect only if the narratives truly rejoin. If paths never reconnect, give each a satisfying endpoint rather than leaving one looking unfinished.

Mechanics are version- and implementation-sensitive. Do not invent a mission field for mutual exclusivity. Verify the actual gating pattern in the target EU4 version and inspect local vanilla examples. Where separately gated mission series are used, make sure series swapping, flags, localisation, and save/load behavior are tested.

## Learning from reference trees

Use local indexes to study structure without copying implementation blindly:

```text
eu4kb references
eu4kb examples required_missions --reference "EU4 Vanilla 1.37.5" --json
eu4kb examples required_missions --reference "Enter the Desolate Ground - Original" --json
eu4kb find-symbol <mission_id> --reference "Lotharingian - Enter the Desolate Ground (English)" --json
```

Vanilla/DLC trees are useful for patch-compatible syntax, pacing, readable prerequisites, and UI conventions. Lotharingian's Enter the Desolate Ground installation is a benchmark for large interconnected trees and for how missions can coordinate with decisions, disasters, and events. Inspect both the original implementation and its English localisation reference. Extract principles—graph shape, milestone cadence, reward escalation, narrative linkage—not identifiers, text, or whole subtrees.

## Machine-readable topology

`eu4kb analyze-missions` emits a topology schema containing, for every node:

```text
mission
position
slot
series
prerequisites
children
depth
branch
convergence
divergence
visual_neighbors
component
```

`branch` is the set of local graph roots that can reach the mission. Multiple roots indicate branch synthesis. `depth` is the longest local prerequisite path from a root; it is null for cyclic nodes. Visual neighbors are the nearest explicitly positioned missions to the left, right, above, and below, plus coordinate collisions. Components are weakly connected prerequisite graphs.

```text
eu4kb analyze-missions C:\mods\my_mod --mission abc_unify_the_realm --json
eu4kb analyze-missions C:\mods\my_mod\missions\ABC_Missions.txt --json
eu4kb analyze-missions C:\mods\my_mod --series abc_diplomacy --max-gap 3
```

The analyzer reports:

- cycles, unresolved prerequisites, invalid/implicit coordinates, and same-cell collisions;
- direct-model crossing lines and connectors passing through missions;
- upward or very long prerequisite jumps;
- excessive width, height, low density, and large vertical gaps;
- isolated/disconnected components;
- transitively redundant prerequisite edges;
- overly linear trees and poorly balanced divergence spans;
- structurally weak convergence;
- repeated requirement/reward structures;
- missing triggers, effects, and icons.

Crossing and collision analysis models connectors as direct segments between mission coordinates. The game interface may route them differently, so these are design warnings that require an in-game visual check, not claims about renderer internals. Disconnected components may be intentional separate `potential` trees or dependency-owned branches, so they remain `UNCERTAIN`.

## Final review checklist

- The launcher loads the mod and `error.log` has no new mission/script errors.
- Every series has correct potential, slot, and generic/specific behavior.
- Every mission has an explicit role, icon, title, description, requirement, and reward.
- Every visible key is localised and every custom sprite resolves.
- Prerequisites form an acyclic, intentional graph.
- The tree has readable branches, meaningful milestones, and justified convergence/divergence.
- No connector crosses, runs upward unexpectedly, passes through a node, or becomes unreadably long in game.
- Whitespace and asymmetry are deliberate.
- Early, middle, and late objectives match plausible campaign pacing.
- Alternative routes are mechanically enforced, visually legible, and tested after save/load and any mission-series swap.
- `validate`, `localization-check`, `diagnose-mod`, and `analyze-missions` have been reviewed.
- The final tree has been opened in game at the target resolution/UI scale and refined from the actual rendered layout.
