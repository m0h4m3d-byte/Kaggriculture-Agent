"""
task.py - Task definitions for the agent.
"""

from enum import Enum, auto
from typing import Optional, Tuple, Any
from dataclasses import dataclass, field


class TaskPriority(Enum):
    """Priority levels for tasks."""
    CRITICAL = auto()   # Water dying plants
    HIGH = auto()       # Harvest ready crops
    NORMAL = auto()     # Plant, fertilize
    LOW = auto()        # Move to better location
    BACKGROUND = auto() # Only if nothing else


@dataclass
class Task:
    """A task for the agent to perform."""
    action_type: str  # "PLANT", "WATER", "HARVEST", "FERTILIZE", "MOVE_TO",
                      # "PASS", "FEED", "CARE", "COLLECT_FERTILIZER",
                      # "BUILD_COOP", "BUILD_PASTURE", "PICKUP", "PLACE", "DROP"
    target: Optional[Tuple[int, int]] = None
    crop: Optional[str] = None
    item: Optional[str] = None
    priority: TaskPriority = TaskPriority.NORMAL
    metadata: dict = field(default_factory=dict)


class TaskBuilder:
    """Helper for creating common tasks."""
    
    @staticmethod
    def plant(crop: str) -> Task:
        return Task("PLANT", crop=crop, priority=TaskPriority.NORMAL)
    
    @staticmethod
    def water() -> Task:
        return Task("WATER", priority=TaskPriority.CRITICAL)
    
    @staticmethod
    def harvest() -> Task:
        return Task("HARVEST", priority=TaskPriority.HIGH)
    
    @staticmethod
    def fertilize() -> Task:
        return Task("FERTILIZE", priority=TaskPriority.NORMAL)
    
    @staticmethod
    def move_to(target: Tuple[int, int]) -> Task:
        return Task("MOVE_TO", target=target, priority=TaskPriority.LOW)
    
    @staticmethod
    def drop() -> Task:
        return Task("DROP", priority=TaskPriority.HIGH)

    @staticmethod
    def feed() -> Task:
        return Task("FEED", priority=TaskPriority.CRITICAL)

    @staticmethod
    def care() -> Task:
        return Task("CARE", priority=TaskPriority.NORMAL)

    @staticmethod
    def collect_fertilizer() -> Task:
        return Task("COLLECT_FERTILIZER", priority=TaskPriority.NORMAL)

    @staticmethod
    def pickup(item: str) -> Task:
        return Task("PICKUP", item=item, priority=TaskPriority.HIGH)

    @staticmethod
    def place(item: str) -> Task:
        return Task("PLACE", item=item, priority=TaskPriority.NORMAL)

    @staticmethod
    def build_structure(structure: str) -> Task:
        return Task("BUILD_" + structure, priority=TaskPriority.NORMAL)

    @staticmethod
    def pass_action() -> Task:
        return Task("PASS", priority=TaskPriority.BACKGROUND)