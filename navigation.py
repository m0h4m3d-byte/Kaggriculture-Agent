"""
navigation.py

Navigation and pathfinding system for the Kaggriculture Agent.
Handles movement planning and path finding across the farm.
"""

from typing import List, Tuple, Optional, Set, Dict
from collections import deque
from gamestate import GameState, Position
from constants import NORTH, SOUTH, EAST, WEST


# Type aliases
Path = List[Position]
Direction = str


def get_adjacent_positions(pos: Position) -> List[Tuple[Position, Direction]]:
    """
    Get all orthogonally adjacent positions with their directions.
    
    Returns:
        List of ((x, y), direction) tuples
    """
    x, y = pos
    return [
        ((x, y - 1), NORTH),
        ((x, y + 1), SOUTH),
        ((x - 1, y), WEST),
        ((x + 1, y), EAST),
    ]


def get_adjacent_positions_without_direction(pos: Position) -> List[Position]:
    """Get all orthogonally adjacent positions without directions."""
    return [pos for pos, _ in get_adjacent_positions(pos)]


def manhattan_distance(pos1: Position, pos2: Position) -> int:
    """Calculate Manhattan distance between two positions."""
    return abs(pos1[0] - pos2[0]) + abs(pos1[1] - pos2[1])


def euclidean_distance(pos1: Position, pos2: Position) -> float:
    """Calculate Euclidean distance between two positions."""
    return ((pos1[0] - pos2[0]) ** 2 + (pos1[1] - pos2[1]) ** 2) ** 0.5


def find_path_bfs(
    state: GameState,
    start: Position,
    target: Position,
    avoid_occupied: bool = True,
    avoid_locked: bool = False
) -> Optional[Path]:
    """
    Find the shortest path using BFS.
    
    Args:
        state: Current game state
        start: Starting position (x, y)
        target: Target position (x, y)
        avoid_occupied: Whether to avoid tiles with plants/animals
        avoid_locked: Whether locked tiles are considered passable
    
    Returns:
        List of positions forming the path, or None if no path exists
    """
    if start == target:
        return [start]
    
    visited: Set[Position] = set()
    queue: deque = deque([(start, [start])])
    
    while queue:
        pos, path = queue.popleft()
        
        if pos in visited:
            continue
        visited.add(pos)
        
        for next_pos, _ in get_adjacent_positions(pos):
            # Check if we reached the target
            if next_pos == target:
                return path + [next_pos]
            
            # Skip if already visited
            if next_pos in visited:
                continue
            
            # Check if tile is passable
            tile = state.get_tile(next_pos[0], next_pos[1])
            if tile is None:
                continue
            
            # Locked tiles are passable by default
            if tile.is_locked and avoid_locked:
                continue
            
            if avoid_occupied and tile.is_occupied:
                continue
            
            queue.append((next_pos, path + [next_pos]))
    
    return None


def find_path_astar(
    state: GameState,
    start: Position,
    target: Position,
    avoid_occupied: bool = True,
    avoid_locked: bool = False
) -> Optional[Path]:
    """
    Find the shortest path using A* with Manhattan distance heuristic.
    
    Args:
        state: Current game state
        start: Starting position (x, y)
        target: Target position (x, y)
        avoid_occupied: Whether to avoid tiles with plants/animals
        avoid_locked: Whether locked tiles are considered passable
    
    Returns:
        List of positions forming the path, or None if no path exists
    """
    from heapq import heappush, heappop
    
    if start == target:
        return [start]
    
    # Priority queue entries: (f_score, counter, position, path)
    counter = 0
    heap = [(manhattan_distance(start, target), counter, start, [start])]
    visited: Set[Position] = set()
    g_scores: Dict[Position, int] = {start: 0}
    
    while heap:
        f_score, _, pos, path = heappop(heap)
        
        if pos in visited:
            continue
        visited.add(pos)
        
        if pos == target:
            return path
        
        for next_pos, _ in get_adjacent_positions(pos):
            if next_pos in visited:
                continue
            
            # Check if tile is passable
            tile = state.get_tile(next_pos[0], next_pos[1])
            if tile is None:
                continue
            
            if tile.is_locked and avoid_locked:
                continue
            
            if avoid_occupied and tile.is_occupied:
                continue
            
            new_g = g_scores[pos] + 1
            if new_g < g_scores.get(next_pos, float('inf')):
                g_scores[next_pos] = new_g
                f = new_g + manhattan_distance(next_pos, target)
                counter += 1
                heappush(heap, (f, counter, next_pos, path + [next_pos]))
    
    return None


def get_next_direction(current: Position, target: Position) -> Optional[Direction]:
    """
    Get the direction to move from current position toward target.
    
    Returns:
        Direction string (NORTH, SOUTH, EAST, WEST) or None if already at target
    """
    if current == target:
        return None
    
    dx = target[0] - current[0]
    dy = target[1] - current[1]
    
    # Prefer moving in the direction with larger displacement
    if abs(dx) >= abs(dy):
        return EAST if dx > 0 else WEST
    else:
        return SOUTH if dy > 0 else NORTH


def get_direction_to_nearest_empty(
    state: GameState,
    start: Position,
    search_radius: int = 8
) -> Optional[Direction]:
    """
    Find the direction to the nearest empty tile.
    
    Args:
        state: Current game state
        start: Starting position (x, y)
        search_radius: How far to search
    
    Returns:
        Direction to move, or None if no empty tile found
    """
    best_pos = None
    best_dist = float('inf')
    
    # Search in expanding squares
    for radius in range(1, search_radius + 1):
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                # Only check the border of the square
                if abs(dx) != radius and abs(dy) != radius:
                    continue
                
                x, y = start[0] + dx, start[1] + dy
                
                if not state.is_inside_bounds(x, y):
                    continue
                
                if state.is_tile_empty(x, y):
                    dist = manhattan_distance(start, (x, y))
                    if dist < best_dist:
                        best_dist = dist
                        best_pos = (x, y)
        
        # If found a tile in this radius, return direction
        if best_pos:
            return get_next_direction(start, best_pos)
    
    return None


def find_nearest_target(
    state: GameState,
    start: Position,
    condition_fn,
    search_radius: int = 10
) -> Optional[Position]:
    """
    Find the nearest tile satisfying a condition.
    
    Args:
        state: Current game state
        start: Starting position (x, y)
        condition_fn: Function that takes (x, y, tile) and returns bool
        search_radius: Maximum search radius
    
    Returns:
        Position of nearest matching tile, or None if not found
    """
    best_pos = None
    best_dist = float('inf')
    
    for radius in range(1, search_radius + 1):
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if abs(dx) != radius and abs(dy) != radius:
                    continue
                
                x, y = start[0] + dx, start[1] + dy
                
                if not state.is_inside_bounds(x, y):
                    continue
                
                tile = state.get_tile(x, y)
                if tile is not None and condition_fn(x, y, tile):
                    dist = manhattan_distance(start, (x, y))
                    if dist < best_dist:
                        best_dist = dist
                        best_pos = (x, y)
        
        if best_pos:
            return best_pos
    
    return None


def is_reachable(
    state: GameState,
    start: Position,
    target: Position,
    avoid_occupied: bool = True
) -> bool:
    """Check if a target position is reachable from start."""
    path = find_path_bfs(state, start, target, avoid_occupied)
    return path is not None