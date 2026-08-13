---
title: 3D asset pipeline and model troubleshooting
source: https://github.com/DaanBroekhof/JoroDox
category: assets
description: "Workflow for inspecting EU4 pdxmesh assets, DAE conversion, materials, textures, shaders, animation links, and asset declarations."
---

# 3D asset pipeline and model troubleshooting

EU4 model work spans source geometry, conversion, engine mesh data, materials and shaders, textures, animations, asset declarations, and callers. Tool support is version-dependent; do not promise arbitrary DAE exporter or shader compatibility.

1. Inspect a working current-EU4 model, its asset declaration, textures, shader settings, animation references, and caller.
2. Normalize transforms, scale, orientation, names, material slots, UVs, skeleton, and animation ranges.
3. Export DAE using settings verified for the selected converter.
4. Convert and inspect pdxmesh metadata before integration.
5. Copy only required textures and animations, preserving expected names and compression or alpha behavior.
6. Add namespaced declarations and callers.
7. Test a minimal static model before animations and variants.
8. Read logs and compare every stage with the working reference.

JoroDox provides MIT-licensed inspection evidence for pdxmesh and EU4 map/history views. Its age makes it secondary workflow evidence, not current converter compatibility. Cross-check the current Wiki and indexed vanilla.
