---
title: AI and content weighting
source: https://github.com/cwtools/cwtools-eu4-config/blob/a85622d368bbb7afca938ed70fdd5eda44aec769/common/ai_army.cwt
category: mechanics
description: "Distinguishes global AI configuration, personalities, content weights, scripted eligibility, defines, and hardcoded behavior."
---

# AI and content weighting

EU4 exposes different AI layers. Do not treat them as one universal scripting API.

- common/ai_army and defines influence global or category-level behavior only where pinned schemas and current vanilla demonstrate fields.
- AI attitudes, AI personalities, ruler personalities, leader personalities, and ancestor personalities are distinct entity types.
- ai_will_do, ai_chance, and weight/modifier blocks weight specific decisions, events, reforms, or options.
- Eligibility decides whether content is possible; weight decides preference among eligible choices.
- Some behavior remains hardcoded. Absence from schemas, the Wiki, and indexed vanilla is not permission to invent a field.

## Agent workflow

1. Identify the AI layer and target patch.
2. Retrieve the exact schema and inspect a current vanilla occurrence.
3. Separate player eligibility, AI eligibility, base weight, modifiers, and random selection.
4. Reuse scripted triggers when repeated logic benefits from a single owner.
5. Test many observations; one AI selection does not validate a weighting model.
6. Check impossible conditions, degenerate weights, economic abuse, and player-only assumptions.

CWTools AI files are validator-schema evidence. They do not prove undocumented strategic decision-making is scriptable.
