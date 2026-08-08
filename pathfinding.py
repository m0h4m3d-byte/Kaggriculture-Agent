"""
pathfinding.py - Pathfinding and navigation using BFS.

Movement rules (verified from the official rules): every tile in the game is
passable - locked quadrants can be crossed, and the farmer/hands may walk over
crops, weeds, and structures. The only movement constraint is the board edge
(moves off the edge are no-ops). Pathfinding is therefore a plain BFS over all
in-bounds tiles.

This module merges the previous navigation.py functionality (finding the nearest
empty tile, plant needing water, ready harvest, shed tile) into one place.
"""

from typing import Callable, List, Optional, Tuple
from collections import deque

from gamestate import GameState, Position, Tile


def get_adjacent_positions(pos: Position) -> List[Tuple[Position, str]]:
    """Get all orthogonally adjacent positions with their direction."""
    x, y = pos
    return [
        ((x, y - 1), "NORTH"),
        ((x, y + 1), "SOUTH"),
        ((x - 1, y), "WEST"),
        ((x + 1, y), "EAST"),
    ]


def get_direction(current: Position, next_pos: Position) -> Optional[str]:
    """Get the direction from `current` to `next_pos` (None if identical)."""
    if current == next_pos:
        return None
    dx = next_pos[0] - current[0]
    dy = next_pos[1] - current[1]
    if abs(dx) >= abs(dy):
        return "EAST" if dx > 0 else "WEST"
    return "SOUTH" if dy > 0 else "NORTH"


def find_path_bfs(state: GameState, start: Position, target: Position) -> Optional[List[Position]]:
    """Shortest path from `start` to `target`. All in-bounds tiles are passable."""
    if start == target:
        return [start]

    width, height = state.width, state.height
    if not (0 <= start[0] < width and 0 <= start[1] < height):
        return None

    visited = {start}
    queue = deque([(start, [start])])

    while queue:
        pos, path = queue.popleft()
        for next_pos, _ in get_adjacent_positions(pos):
            if not (0 <= next_pos[0] < width and 0 <= next_pos[1] < height):
                continue
            if next_pos in visited:
                continue
            visited.add(next_pos)
            new_path = path + [next_pos]
            if next_pos == target:
                return new_path
            queue.append((next_pos, new_path))

    return None


def next_move_direction(state: GameState, start: Position, target: Position) -> Optional[str]:
    """The single direction to step toward `target` (None if already there)."""
    path = find_path_bfs(state, start, target)
    if not path or len(path) < 2:
        return None
    return get_direction(start, path[1])


def nearest_tile(
    state: GameState,
    start: Position,
    predicate: Callable[[int, int, Optional[Tile]], bool],
) -> Optional[Position]:
    """Nearest position satisfying `predicate`, BFS outward from `start`."""
    width, height = state.width, state.height
    if not (0 <= start[0] < width and 0 <= start[1] < height):
        return None

    visited = {start}
    queue = deque([start])

    while queue:
        pos = queue.popleft()
        if predicate(pos[0], pos[1], state.get_tile(pos[0], pos[1])):
            return pos
        for next_pos, _ in get_adjacent_positions(pos):
            if not (0 <= next_pos[0] < width and 0 <= next_pos[1] < height):
                continue
            if next_pos in visited:
                continue
            visited.add(next_pos)
            queue.append(next_pos)

    return None


def nearest_empty(state: GameState, start: Position) -> Optional[Position]:
    """Nearest unlocked empty tile (plantable land)."""
    return nearest_tile(
        state, start,
        lambda x, y, t: t is not None and t.is_empty,
    )


def nearest_plant_needing_water(state: GameState, start: Position) -> Optional[Position]:
    """Nearest plant not yet watered today."""
    return nearest_tile(
        state, start,
        lambda x, y, t: t is not None and t.is_plant and not t.watered_today,
    )


def nearest_ready_harvest(state: GameState, start: Position) -> Optional[Position]:
    """Nearest plant with harvestable yield at or past its first yield day."""
    from crop_lifecycle import CROP_CONFIGS

    def ready(x: int, y: int, t: Optional[Tile]) -> bool:
        if t is None or not t.is_plant or t.yield_units <= 0:
            return False
        config = CROP_CONFIGS.get(t.crop)
        if config is None:
            return False
        return (state.day - t.planted_day) >= config.first_yield_day

    return nearest_tile(state, start, ready)


def nearest_shed_tile(state: GameState, start: Position) -> Optional[Position]:
    """Nearest of the four shed-adjacent center tiles."""
    half = state.board_size // 2
    shed_tiles = [(half - 1, half - 1), (half, half - 1), (half - 1, half), (half, half)]

    best: Optional[Position] = None
    best_len = None
    for st in shed_tiles:
        path = find_path_bfs(state, start, st)
        if path:
            length = len(path)
            if best_len is None or length < best_len:
                best, best_len = st, length
    return best
