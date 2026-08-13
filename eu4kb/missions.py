"""Machine-readable EU4 mission topology and conservative layout analysis."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from typing import Iterable

from .models import Diagnostic, Symbol

MISSION_TOPOLOGY_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class MissionNode:
    mission: str
    position: int | None
    slot: int | None
    series: str | None
    prerequisites: tuple[str, ...]
    children: tuple[str, ...]
    depth: int | None
    branch: tuple[str, ...]
    convergence: bool
    divergence: bool
    visual_neighbors: dict[str, tuple[str, ...]]
    component: str
    file: str
    line: int

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["prerequisites"] = list(self.prerequisites)
        result["children"] = list(self.children)
        result["branch"] = list(self.branch)
        result["visual_neighbors"] = {key: list(value) for key, value in self.visual_neighbors.items()}
        return result


@dataclass(frozen=True)
class MissionTopology:
    source: str
    missions: tuple[MissionNode, ...]
    edges: tuple[dict[str, object], ...]
    components: tuple[dict[str, object], ...]
    metrics: dict[str, object]
    diagnostics: tuple[Diagnostic, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": MISSION_TOPOLOGY_SCHEMA_VERSION,
            "source": self.source,
            "missions": [mission.to_dict() for mission in self.missions],
            "edges": list(self.edges),
            "components": list(self.components),
            "metrics": self.metrics,
            "diagnostics": [item.to_dict() for item in self.diagnostics],
        }


def _integer(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value))
    except ValueError:
        return None


def _bounds(names: Iterable[str], coordinates: dict[str, tuple[int, int]]) -> dict[str, int] | None:
    points = [coordinates[name] for name in names if name in coordinates]
    if not points:
        return None
    slots = [point[0] for point in points]
    positions = [point[1] for point in points]
    return {
        "min_slot": min(slots),
        "max_slot": max(slots),
        "min_position": min(positions),
        "max_position": max(positions),
        "width": max(slots) - min(slots) + 1,
        "height": max(positions) - min(positions) + 1,
    }


def _components(names: set[str], parents: dict[str, tuple[str, ...]], children: dict[str, set[str]]) -> list[set[str]]:
    output: list[set[str]] = []
    remaining = set(names)
    while remaining:
        start = min(remaining)
        component: set[str] = set()
        queue = deque((start,))
        while queue:
            current = queue.popleft()
            if current in component:
                continue
            component.add(current)
            queue.extend(parent for parent in parents[current] if parent in names)
            queue.extend(children[current])
        remaining.difference_update(component)
        output.append(component)
    return sorted(output, key=lambda value: min(value))


def _depths(names: set[str], parents: dict[str, tuple[str, ...]], children: dict[str, set[str]]) -> tuple[dict[str, int | None], dict[str, set[str]]]:
    local_parents = {name: {parent for parent in parents[name] if parent in names} for name in names}
    indegree = {name: len(value) for name, value in local_parents.items()}
    depths: dict[str, int | None] = {name: None for name in names}
    branches: dict[str, set[str]] = {name: set() for name in names}
    queue = deque(sorted(name for name, degree in indegree.items() if degree == 0))
    for name in queue:
        depths[name] = 0
        branches[name].add(name)
    while queue:
        current = queue.popleft()
        for child in sorted(children[current]):
            if depths[current] is not None:
                candidate = depths[current] + 1
                depths[child] = candidate if depths[child] is None else max(depths[child], candidate)
            branches[child].update(branches[current])
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    return depths, branches


def _neighbors(names: set[str], coordinates: dict[str, tuple[int, int]]) -> dict[str, dict[str, tuple[str, ...]]]:
    result: dict[str, dict[str, tuple[str, ...]]] = {}
    for name in names:
        empty = {key: () for key in ("left", "right", "up", "down", "collisions")}
        if name not in coordinates:
            result[name] = empty
            continue
        slot, position = coordinates[name]
        candidates: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for other, (other_slot, other_position) in coordinates.items():
            if other not in names or other == name:
                continue
            if other_slot == slot and other_position == position:
                candidates["collisions"].append((0, other))
            elif other_position == position and other_slot < slot:
                candidates["left"].append((slot - other_slot, other))
            elif other_position == position and other_slot > slot:
                candidates["right"].append((other_slot - slot, other))
            elif other_slot == slot and other_position < position:
                candidates["up"].append((position - other_position, other))
            elif other_slot == slot and other_position > position:
                candidates["down"].append((other_position - position, other))
        for direction, values in candidates.items():
            if direction == "collisions":
                empty[direction] = tuple(sorted(value[1] for value in values))
                continue
            distance = min(value[0] for value in values)
            empty[direction] = tuple(sorted(value[1] for value in values if value[0] == distance))
        result[name] = empty
    return result


def _proper_intersection(first: tuple[tuple[int, int], tuple[int, int]], second: tuple[tuple[int, int], tuple[int, int]]) -> bool:
    def orientation(a: tuple[int, int], b: tuple[int, int], c: tuple[int, int]) -> int:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    a, b = first
    c, d = second
    return orientation(a, b, c) * orientation(a, b, d) < 0 and orientation(c, d, a) * orientation(c, d, b) < 0


def _point_inside_segment(point: tuple[int, int], start: tuple[int, int], end: tuple[int, int]) -> bool:
    if point in {start, end}:
        return False
    cross = (end[0] - start[0]) * (point[1] - start[1]) - (end[1] - start[1]) * (point[0] - start[0])
    return cross == 0 and min(start[0], end[0]) <= point[0] <= max(start[0], end[0]) and min(start[1], end[1]) <= point[1] <= max(start[1], end[1])


def _reachable(start: str, target: str, children: dict[str, set[str]], *, skip: tuple[str, str]) -> bool:
    queue = deque((start,))
    visited: set[str] = set()
    while queue:
        current = queue.popleft()
        if current == target:
            return True
        if current in visited:
            continue
        visited.add(current)
        queue.extend(child for child in children[current] if (current, child) != skip)
    return False


def _cycle_chains(names: set[str], parents: dict[str, tuple[str, ...]]) -> list[tuple[str, ...]]:
    state: dict[str, int] = {name: 0 for name in names}
    stack: list[str] = []
    found: set[tuple[str, ...]] = set()

    def visit(name: str) -> None:
        state[name] = 1
        stack.append(name)
        for parent in parents[name]:
            if parent not in names:
                continue
            if state[parent] == 0:
                visit(parent)
            elif state[parent] == 1:
                start = stack.index(parent)
                cycle = tuple(stack[start:] + [parent])
                rotations = [cycle[index:-1] + cycle[:index] for index in range(len(cycle) - 1)]
                canonical = min(rotations)
                found.add(canonical + (canonical[0],))
        stack.pop()
        state[name] = 2

    for name in sorted(names):
        if state[name] == 0:
            visit(name)
    return sorted(found)


def _branch_span(start: str, component: set[str], parents: dict[str, tuple[str, ...]], children: dict[str, set[str]]) -> int:
    visited: set[str] = set()
    queue = deque((start,))
    while queue:
        current = queue.popleft()
        if current in visited or current not in component:
            continue
        if current != start and len([parent for parent in parents[current] if parent in component]) > 1:
            continue
        visited.add(current)
        queue.extend(children[current])
    return len(visited)


def select_connected_missions(symbols: Iterable[Symbol], seeds: Iterable[str]) -> tuple[Symbol, ...]:
    """Select every mission in the weakly connected components containing seeds."""

    mission_symbols = tuple(item for item in symbols if item.kind == "mission")
    names = {item.name for item in mission_symbols}
    neighbors: dict[str, set[str]] = {name: set() for name in names}
    for item in mission_symbols:
        for prerequisite in item.metadata.get("required_missions", []):
            prerequisite = str(prerequisite)
            if prerequisite in names:
                neighbors[item.name].add(prerequisite)
                neighbors[prerequisite].add(item.name)
    selected: set[str] = set()
    queue = list(sorted(set(seeds) & names))
    while queue:
        current = queue.pop()
        if current in selected:
            continue
        selected.add(current)
        queue.extend(neighbors[current] - selected)
    return tuple(item for item in mission_symbols if item.name in selected)


def analyze_mission_topology(
    symbols: Iterable[Symbol],
    *,
    source: str = "project",
    max_width: int = 5,
    max_height: int = 25,
    max_gap: int = 4,
    review_disconnected: bool = True,
) -> MissionTopology:
    """Build a graph from indexed missions and report technical/layout risks.

    Geometry findings are evaluated within prerequisite-connected components.
    This avoids treating unrelated conditional country trees as one canvas.
    """

    mission_symbols = tuple(sorted((item for item in symbols if item.kind == "mission"), key=lambda item: (item.name, item.file, item.line)))
    by_name = {item.name: item for item in mission_symbols}
    names = set(by_name)
    parents = {
        item.name: tuple(dict.fromkeys(str(value) for value in item.metadata.get("required_missions", [])))
        for item in mission_symbols
    }
    children: dict[str, set[str]] = {name: set() for name in names}
    for child, prerequisites in parents.items():
        for parent in prerequisites:
            if parent in names:
                children[parent].add(child)
    depths, branches = _depths(names, parents, children)
    components = _components(names, parents, children)
    component_ids = {name: f"component-{number}" for number, component in enumerate(components, 1) for name in component}
    diagnostics: list[Diagnostic] = []
    for chain in _cycle_chains(names, parents):
        symbol = by_name[chain[0]]
        diagnostics.append(Diagnostic("ERROR", "MIS003", f"cyclic mission dependency: {' -> '.join(chain)}", symbol.file, symbol.line))
    for child, prerequisites in parents.items():
        for prerequisite in prerequisites:
            if prerequisite not in names:
                symbol = by_name[child]
                diagnostics.append(Diagnostic("WARNING", "MIS001", f"required mission {prerequisite!r} is not defined in the analyzed selection; it may come from vanilla or a dependency", symbol.file, symbol.line))
    coordinates: dict[str, tuple[int, int]] = {}
    for symbol in mission_symbols:
        slot_raw = symbol.metadata.get("slot")
        position_raw = symbol.metadata.get("position")
        slot = _integer(slot_raw)
        position = _integer(position_raw)
        if slot_raw is not None and slot is None:
            diagnostics.append(Diagnostic("ERROR", "MIS100", f"mission {symbol.name!r} has non-integer slot {slot_raw!r}", symbol.file, symbol.line))
        if position_raw is not None and position is None:
            diagnostics.append(Diagnostic("ERROR", "MIS101", f"mission {symbol.name!r} has non-integer position {position_raw!r}", symbol.file, symbol.line))
        if slot is not None and position is not None:
            coordinates[symbol.name] = (slot, position)
        elif position_raw is None:
            diagnostics.append(Diagnostic("INFO", "MIS102", f"mission {symbol.name!r} has an implicit position; exact visual topology depends on load and override order", symbol.file, symbol.line, suggestion="Use an explicit position while designing a deliberate tree layout."))

    series_occupied: dict[tuple[str, str, int, int], str] = {}
    for symbol in mission_symbols:
        if symbol.name not in coordinates:
            continue
        series = str(symbol.metadata.get("series", symbol.parent or ""))
        key = (symbol.file, series, *coordinates[symbol.name])
        previous = series_occupied.get(key)
        if previous:
            slot, position = coordinates[symbol.name]
            diagnostics.append(Diagnostic("WARNING", "MIS002", f"mission slot {slot}, position {position} is also occupied by {previous!r} in series {series!r}", symbol.file, symbol.line, suggestion="Move one mission; missions in the same loaded series cannot share a visual cell."))
        else:
            series_occupied[key] = symbol.name

    neighbor_map: dict[str, dict[str, tuple[str, ...]]] = {}
    for component in components:
        neighbor_map.update(_neighbors(component, coordinates))
    component_payloads: list[dict[str, object]] = []
    edge_payloads: list[dict[str, object]] = []
    for child in sorted(names):
        for parent in parents[child]:
            edge: dict[str, object] = {"from": parent, "to": child, "local": parent in names}
            if parent in coordinates:
                edge["from_coordinate"] = {"slot": coordinates[parent][0], "position": coordinates[parent][1]}
            if child in coordinates:
                edge["to_coordinate"] = {"slot": coordinates[child][0], "position": coordinates[child][1]}
            edge_payloads.append(edge)

    for number, component in enumerate(components, 1):
        identifier = f"component-{number}"
        bounds = _bounds(component, coordinates)
        local_edges = [(parent, child) for child in component for parent in parents[child] if parent in component]
        roots = sorted(name for name in component if not any(parent in component for parent in parents[name]))
        component_payloads.append({
            "id": identifier,
            "missions": sorted(component),
            "mission_count": len(component),
            "roots": roots,
            "bounds": bounds,
        })
        occupied: dict[tuple[int, int], str] = {}
        for name in sorted(component):
            if name not in coordinates:
                continue
            previous = occupied.get(coordinates[name])
            if previous:
                symbol = by_name[name]
                previous_symbol = by_name[previous]
                same_series = symbol.file == previous_symbol.file and symbol.parent == previous_symbol.parent
                if not same_series:
                    slot, position = coordinates[name]
                    diagnostics.append(Diagnostic("WARNING", "MIS002", f"mission slot {slot}, position {position} is also occupied by {previous!r} in {identifier}", symbol.file, symbol.line, suggestion="Move one mission or verify that the missions can never appear in the same loaded tree."))
            else:
                occupied[coordinates[name]] = name
        if bounds:
            area = bounds["width"] * bounds["height"]
            positioned = sum(name in coordinates for name in component)
            if bounds["width"] > max_width:
                symbol = by_name[min(component)]
                diagnostics.append(Diagnostic("WARNING", "MIS111", f"{identifier} spans {bounds['width']} slots; the default mission interface is five columns", symbol.file, symbol.line, suggestion="Compress the layout or confirm the mod supplies compatible mission interface changes."))
            if bounds["height"] > max_height:
                symbol = by_name[min(component)]
                diagnostics.append(Diagnostic("INFO", "MIS112", f"{identifier} spans {bounds['height']} rows, which may create excessive scrolling and weaken visual pacing", symbol.file, symbol.line, suggestion="Group the campaign into readable arcs and use milestone convergence to control height."))
            if positioned >= 6 and area and positioned / area < 0.20:
                symbol = by_name[min(component)]
                diagnostics.append(Diagnostic("INFO", "MIS113", f"{identifier} uses only {positioned} of {area} cells inside its bounds; review large unexplained empty regions", symbol.file, symbol.line, suggestion="Keep whitespace intentional and use it to separate named narrative sections."))
        for slot in sorted({coordinates[name][0] for name in component if name in coordinates}):
            values = sorted((coordinates[name][1], name) for name in component if name in coordinates and coordinates[name][0] == slot)
            for (before, before_name), (after, after_name) in zip(values, values[1:]):
                if after - before - 1 > max_gap:
                    symbol = by_name[after_name]
                    diagnostics.append(Diagnostic("INFO", "MIS114", f"slot {slot} has a {after - before - 1}-row gap between {before_name!r} and {after_name!r}", symbol.file, symbol.line, suggestion="Confirm the gap separates deliberate sections rather than accidental position drift."))
        positioned_edges = [(parent, child) for parent, child in local_edges if parent in coordinates and child in coordinates]
        for index, (first_parent, first_child) in enumerate(positioned_edges):
            first_segment = (coordinates[first_parent], coordinates[first_child])
            for second_parent, second_child in positioned_edges[index + 1:]:
                if {first_parent, first_child} & {second_parent, second_child}:
                    continue
                if _proper_intersection(first_segment, (coordinates[second_parent], coordinates[second_child])):
                    symbol = by_name[second_child]
                    diagnostics.append(Diagnostic("WARNING", "MIS110", f"prerequisite connectors {first_parent!r} -> {first_child!r} and {second_parent!r} -> {second_child!r} cross in the direct layout model", symbol.file, symbol.line, suggestion="Reorder slots/positions or converge branches before they cross; verify final routing in game."))
            for other in component - {first_parent, first_child}:
                if other in coordinates and _point_inside_segment(coordinates[other], *first_segment):
                    symbol = by_name[first_child]
                    diagnostics.append(Diagnostic("WARNING", "MIS115", f"connector {first_parent!r} -> {first_child!r} passes through mission {other!r} in the direct layout model", symbol.file, symbol.line, suggestion="Move the intermediate mission or reroute the dependency to avoid a visual collision."))
            parent_slot, parent_position = coordinates[first_parent]
            child_slot, child_position = coordinates[first_child]
            if child_position < parent_position:
                symbol = by_name[first_child]
                diagnostics.append(Diagnostic("WARNING", "MIS116", f"dependency {first_parent!r} -> {first_child!r} flows upward from row {parent_position} to {child_position}", symbol.file, symbol.line, suggestion="Prefer top-to-bottom campaign flow unless the reversal is an intentional visual statement."))
            if abs(child_slot - parent_slot) > 3 or child_position - parent_position > 6:
                symbol = by_name[first_child]
                diagnostics.append(Diagnostic("INFO", "MIS117", f"dependency {first_parent!r} -> {first_child!r} makes a large visual leap", symbol.file, symbol.line, suggestion="Add a meaningful milestone, adjust spacing, or verify that the long connector remains readable."))
        for parent, child in local_edges:
            if _reachable(parent, child, children, skip=(parent, child)):
                symbol = by_name[child]
                diagnostics.append(Diagnostic("INFO", "MIS118", f"direct prerequisite {parent!r} -> {child!r} is transitively redundant", symbol.file, symbol.line, suggestion="Remove the redundant edge unless the extra connector communicates deliberate convergence."))
        junctions = sum(len(children[name]) > 1 or len([parent for parent in parents[name] if parent in component]) > 1 for name in component)
        maximum_depth = max((depths[name] or 0 for name in component), default=0)
        if len(component) >= 8 and maximum_depth + 1 >= len(component) * 0.8 and junctions <= 1:
            symbol = by_name[min(component)]
            diagnostics.append(Diagnostic("INFO", "MIS119", f"{identifier} is highly linear ({len(component)} missions, depth {maximum_depth})", symbol.file, symbol.line, suggestion="Consider meaningful parallel arcs, divergence, or milestone convergence instead of one long column."))
        for name in sorted(component):
            local_parents = [parent for parent in parents[name] if parent in component]
            if len(local_parents) > 1:
                common_grandparents = set.intersection(*({parent for parent in parents[value] if parent in component} for value in local_parents))
                if common_grandparents:
                    symbol = by_name[name]
                    diagnostics.append(Diagnostic("INFO", "MIS120", f"convergence at {name!r} immediately rejoins sibling paths from {', '.join(sorted(common_grandparents))}", symbol.file, symbol.line, suggestion="Confirm that each short branch represents a real choice or distinct campaign achievement."))
            local_children = sorted(children[name] & component)
            if len(local_children) > 1:
                spans = [(child, _branch_span(child, component, parents, children)) for child in local_children]
                sizes = [size for _, size in spans]
                if min(sizes) > 0 and max(sizes) >= min(sizes) * 3 and max(sizes) - min(sizes) >= 4:
                    symbol = by_name[name]
                    rendered = ", ".join(f"{child}={size}" for child, size in spans)
                    diagnostics.append(Diagnostic("INFO", "MIS128", f"divergence at {name!r} has poorly balanced branch spans ({rendered})", symbol.file, symbol.line, suggestion="Balance branch pacing or make the asymmetry visibly and narratively intentional."))
        if len(component) == 1 and len(names) > 1:
            name = next(iter(component))
            symbol = by_name[name]
            diagnostics.append(Diagnostic("UNCERTAIN", "MIS121", f"mission {name!r} is isolated from every locally indexed mission", symbol.file, symbol.line, suggestion="Verify that isolation is intentional or that prerequisites supplied by another dependency are indexed."))

    if review_disconnected and len(components) > 1 and len(names) > 1:
        symbol = by_name[min(names)]
        diagnostics.append(Diagnostic("UNCERTAIN", "MIS122", f"the selection contains {len(components)} disconnected mission components", symbol.file, symbol.line, suggestion="Confirm these are separate potential trees; otherwise connect narrative branches through meaningful milestones."))

    signature_fields = (("trigger_signature", "requirements", "MIS123"), ("effect_signature", "rewards", "MIS124"))
    for field, label, code in signature_fields:
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for symbol in mission_symbols:
            signature = symbol.metadata.get(field)
            if signature:
                groups[(component_ids[symbol.name], str(signature))].append(symbol.name)
        for values in groups.values():
            if len(values) < 3:
                continue
            first = by_name[min(values)]
            diagnostics.append(Diagnostic("INFO", code, f"{len(values)} missions have structurally identical {label}: {', '.join(sorted(values)[:6])}" + (" ..." if len(values) > 6 else ""), first.file, first.line, suggestion=f"Review repeated {label} for filler; repetition is acceptable only when it reinforces a deliberate pattern."))
    for symbol in mission_symbols:
        if not symbol.metadata.get("has_trigger") and not symbol.metadata.get("completed_by"):
            diagnostics.append(Diagnostic("WARNING", "MIS125", f"mission {symbol.name!r} has no trigger or completed_by date", symbol.file, symbol.line, suggestion="Give the mission a meaningful, country-scope completion requirement."))
        if not symbol.metadata.get("has_effect"):
            diagnostics.append(Diagnostic("INFO", "MIS126", f"mission {symbol.name!r} has no effect block", symbol.file, symbol.line, suggestion="Give the milestone a worthwhile reward or document why it is intentionally rewardless."))
        if not symbol.metadata.get("icon"):
            diagnostics.append(Diagnostic("INFO", "MIS127", f"mission {symbol.name!r} does not declare an icon", symbol.file, symbol.line, suggestion="Choose a readable icon that reinforces the mission's branch and milestone role."))

    nodes = tuple(
        MissionNode(
            mission=symbol.name,
            position=_integer(symbol.metadata.get("position")),
            slot=_integer(symbol.metadata.get("slot")),
            series=str(symbol.metadata.get("series")) if symbol.metadata.get("series") is not None else symbol.parent,
            prerequisites=parents[symbol.name],
            children=tuple(sorted(children[symbol.name])),
            depth=depths[symbol.name],
            branch=tuple(sorted(branches[symbol.name])),
            convergence=len(parents[symbol.name]) > 1,
            divergence=len(children[symbol.name]) > 1,
            visual_neighbors=neighbor_map[symbol.name],
            component=component_ids[symbol.name],
            file=symbol.file,
            line=symbol.line,
        )
        for symbol in mission_symbols
    )
    bounds = _bounds(names, coordinates)
    metrics = {
        "mission_count": len(names),
        "edge_count": len(edge_payloads),
        "component_count": len(components),
        "positioned_missions": len(coordinates),
        "roots": sorted(name for name in names if not any(parent in names for parent in parents[name])),
        "convergences": sum(node.convergence for node in nodes),
        "divergences": sum(node.divergence for node in nodes),
        "bounds": bounds,
    }
    unique = {(item.severity, item.code, item.file, item.line, item.message): item for item in diagnostics}
    ordered = tuple(sorted(unique.values(), key=lambda item: ({"ERROR": 0, "WARNING": 1, "UNCERTAIN": 2, "INFO": 3}[item.severity], item.file or "", item.line or 0, item.code, item.message)))
    return MissionTopology(source, nodes, tuple(edge_payloads), tuple(component_payloads), metrics, ordered)
