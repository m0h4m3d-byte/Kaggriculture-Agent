"""
task.py

Task system for the Kaggriculture Agent.
Defines tasks that the agent can perform with priorities.
"""

from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from gamestate import GameState, Position
from actions import FarmerAction, MarketAction, ActionBuilder, MarketBuilder
from crop_lifecycle import CROP_CONFIGS  # ✅ Added import
from constants import WHEAT, CROPS


class TaskPriority(Enum):
    """Priority levels for tasks."""
    CRITICAL = auto()   # Must be done immediately (e.g., water a wilting plant)
    HIGH = auto()       # Very important (e.g., harvest ready crops)
    NORMAL = auto()     # Standard tasks (e.g., plant seeds)
    LOW = auto()        # Can be delayed (e.g., move to better location)
    BACKGROUND = auto() # Only do if nothing else (e.g., optimize layout)


@dataclass
class Task:
    """A task that the agent can perform."""
    
    name: str
    priority: TaskPriority
    farmer_action: Optional[FarmerAction] = None
    market_actions: List[MarketAction] = field(default_factory=list)
    hand_actions: List[FarmerAction] = field(default_factory=list)
    target_position: Optional[Position] = None
    condition: Optional[Callable[['Task', GameState], bool]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def is_available(self, state: GameState) -> bool:
        """Check if this task can be performed."""
        if self.condition:
            return self.condition(self, state)
        return True
    
    def __lt__(self, other: 'Task') -> bool:
        """Sort by priority (higher priority first)."""
        return self.priority.value < other.priority.value


class TaskBuilder:
    """Builder for creating common tasks."""
    
    @staticmethod
    def plant_task(crop: str, position: Optional[Position] = None) -> Task:
        """Create a task to plant a crop."""
        return Task(
            name=f"Plant_{crop}",
            priority=TaskPriority.HIGH,
            farmer_action=ActionBuilder.plant(crop),
            target_position=position,
            condition=lambda t, s: s.private_state.get_seed_count(crop) > 0
        )
    
    @staticmethod
    def water_task(position: Optional[Position] = None) -> Task:
        """Create a task to water a plant."""
        return Task(
            name="Water",
            priority=TaskPriority.CRITICAL,
            farmer_action=ActionBuilder.water(),
            target_position=position,
            condition=lambda t, s: True
        )
    
    @staticmethod
    def harvest_task(position: Optional[Position] = None) -> Task:
        """Create a task to harvest a plant."""
        return Task(
            name="Harvest",
            priority=TaskPriority.HIGH,
            farmer_action=ActionBuilder.harvest(),
            target_position=position,
            condition=lambda t, s: True
        )
    
    @staticmethod
    def fertilize_task(position: Optional[Position] = None) -> Task:
        """Create a task to fertilize a plant."""
        return Task(
            name="Fertilize",
            priority=TaskPriority.NORMAL,
            farmer_action=ActionBuilder.fertilize(),
            target_position=position,
            condition=lambda t, s: True
        )
    
    @staticmethod
    def move_to_task(target: Position) -> Task:
        """Create a task to move to a position."""
        return Task(
            name=f"Move_to_{target}",
            priority=TaskPriority.LOW,
            target_position=target,
            condition=lambda t, s: True
        )
    
    @staticmethod
    def buy_seed_task(crop: str, quantity: int = 1) -> Task:
        """Create a task to buy seeds."""
        # ✅ Fixed: Use CROP_CONFIGS imported from crop_lifecycle
        config = CROP_CONFIGS.get(crop)
        cost = config.seed_cost if config else 10
        return Task(
            name=f"Buy_{crop}_seed",
            priority=TaskPriority.NORMAL,
            market_actions=[MarketBuilder.buy_seed(crop, quantity)],
            condition=lambda t, s: s.money >= cost * quantity
        )
    
    @staticmethod
    def sell_task(item: str, quantity: int = 1) -> Task:
        """Create a task to sell items."""
        return Task(
            name=f"Sell_{item}",
            priority=TaskPriority.NORMAL,
            market_actions=[MarketBuilder.sell(item, quantity)],
            condition=lambda t, s: s.private_state.get_shed_count(item) >= quantity
        )
    
    @staticmethod
    def hire_task() -> Task:
        """Create a task to hire a farm hand."""
        return Task(
            name="Hire",
            priority=TaskPriority.HIGH,
            market_actions=[MarketBuilder.hire()],
            condition=lambda t, s: s.money >= 1  # Cost depends on hires_today
        )
    
    @staticmethod
    def buy_land_task() -> Task:
        """Create a task to buy more land."""
        return Task(
            name="Buy_Land",
            priority=TaskPriority.NORMAL,
            market_actions=[MarketBuilder.buy_land()],
            condition=lambda t, s: s.money >= 1000  # Minimum land cost
        )


class TaskManager:
    """Manages tasks and their priorities."""
    
    def __init__(self):
        self.tasks: List[Task] = []
    
    def add_task(self, task: Task) -> None:
        """Add a task to the queue."""
        self.tasks.append(task)
    
    def add_tasks(self, tasks: List[Task]) -> None:
        """Add multiple tasks to the queue."""
        self.tasks.extend(tasks)
    
    def clear(self) -> None:
        """Clear all tasks."""
        self.tasks.clear()
    
    def get_next_task(self, state: GameState) -> Optional[Task]:
        """Get the highest priority available task."""
        available = [t for t in self.tasks if t.is_available(state)]
        if not available:
            return None
        return min(available)  # Highest priority (lowest enum value)
    
    def get_all_available(self, state: GameState) -> List[Task]:
        """Get all available tasks sorted by priority."""
        available = [t for t in self.tasks if t.is_available(state)]
        return sorted(available)
    
    def remove_task(self, task: Task) -> None:
        """Remove a specific task from the queue."""
        if task in self.tasks:
            self.tasks.remove(task)
    
    def remove_completed(self, task: Task) -> None:
        """Remove a completed task."""
        self.remove_task(task)
    
    def get_tasks_by_priority(self, priority: TaskPriority) -> List[Task]:
        """Get all tasks with a specific priority."""
        return [t for t in self.tasks if t.priority == priority]