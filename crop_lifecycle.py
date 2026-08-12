"""
crop_lifecycle.py

Complete crop lifecycle management for all 5 crops.
Handles growth, watering, fertilization, and harvest yields.
"""

from typing import Dict, Optional
from dataclasses import dataclass
from constants import (
    WHEAT, CARROT, TOMATO, STRAWBERRY, MELON,
    CROPS
)


@dataclass(frozen=True)
class CropConfig:
    """Immutable configuration for a crop type."""
    name: str
    seed_cost: int
    base_price: int
    first_yield_day: int
    max_yield_day: int
    max_yield_with_fertilizer: int
    max_yield_without_fertilizer: int
    is_ongoing: bool
    total_yields: int  # Number of scheduled yields for ongoing crops
    bonus_window_start: int  # When watering bonus starts (ceil(max_yield_day/2))
    interval: int = 1  # Days between scheduled yields (STRAWBERRY=2, TOMATO=1)
    
    @property
    def max_lifespan_day(self) -> int:
        """Day when plant starts decaying."""
        if self.is_ongoing:
            # Starts decaying after all scheduled yields complete
            return self.max_yield_day + 1
        return self.max_yield_day + 1

    @property
    def last_yield_day(self) -> int:
        """Last scheduled production day for ongoing crops (else max_yield_day).
        Strawberry: yields at 10, 12, 14, 16 (interval 2). Tomato: 8..11."""
        if not self.is_ongoing:
            return self.max_yield_day
        return self.first_yield_day + self.interval * (self.total_yields - 1)


# Complete crop configurations
CROP_CONFIGS: Dict[str, CropConfig] = {
    WHEAT: CropConfig(
        name=WHEAT,
        seed_cost=10,
        base_price=25,
        first_yield_day=2,
        max_yield_day=4,
        max_yield_with_fertilizer=6,
        max_yield_without_fertilizer=3,  # engine: +1 per watered bonus-window day
        is_ongoing=False,
        total_yields=1,
        bonus_window_start=2,  # ceil(4/2) = 2
    ),
    CARROT: CropConfig(
        name=CARROT,
        seed_cost=20,
        base_price=35,
        first_yield_day=2,
        max_yield_day=3,
        max_yield_with_fertilizer=4,
        max_yield_without_fertilizer=2,
        is_ongoing=False,
        total_yields=1,
        bonus_window_start=2,  # ceil(3/2) = 2
    ),
    TOMATO: CropConfig(
        name=TOMATO,
        seed_cost=50,
        base_price=60,
        first_yield_day=8,
        max_yield_day=11,
        max_yield_with_fertilizer=4,
        max_yield_without_fertilizer=4,
        is_ongoing=True,
        total_yields=4,  # Ages 8, 9, 10, 11
        bonus_window_start=8,
        interval=1,
    ),
    STRAWBERRY: CropConfig(
        name=STRAWBERRY,
        seed_cost=100,
        base_price=120,
        first_yield_day=10,
        max_yield_day=16,
        max_yield_with_fertilizer=4,
        max_yield_without_fertilizer=4,
        is_ongoing=True,
        total_yields=4,  # Ages 10, 12, 14, 16
        bonus_window_start=10,
        interval=2,
    ),
    MELON: CropConfig(
        name=MELON,
        seed_cost=80,
        base_price=250,
        first_yield_day=10,
        max_yield_day=12,  # engine: bonus watering window runs days 6-12
        max_yield_with_fertilizer=6,
        max_yield_without_fertilizer=6,
        is_ongoing=False,
        total_yields=1,
        bonus_window_start=6,  # (max_yield_day + 1) // 2 = 6
    ),
}


def get_crop_config(crop_name: str) -> Optional[CropConfig]:
    """Get configuration for a crop by name."""
    return CROP_CONFIGS.get(crop_name)


def get_crop_age(planted_day: int, current_day: int) -> int:
    """Calculate the age of a crop in days."""
    return current_day - planted_day


def is_ready_to_harvest(crop_name: str, age: int) -> bool:
    """Check if a crop is ready for first harvest."""
    config = get_crop_config(crop_name)
    if not config:
        return False
    return age >= config.first_yield_day


def is_in_bonus_window(crop_name: str, age: int) -> bool:
    """Check if crop is in the watering bonus window."""
    config = get_crop_config(crop_name)
    if not config:
        return False
    return config.bonus_window_start <= age <= config.max_yield_day


def calculate_harvest_yield(
    crop_name: str,
    age: int,
    is_fertilized: bool,
    watered_days_in_bonus: int,
    yield_so_far: int = 0
) -> int:
    """
    Calculate the harvest yield for a crop.
    
    Args:
        crop_name: Type of crop
        age: Current age in days
        is_fertilized: Whether the crop is fertilized
        watered_days_in_bonus: Number of days watered during bonus window
        yield_so_far: Total harvested so far (for ongoing crops)
    
    Returns:
        Current yield_units available on the tile
    """
    config = get_crop_config(crop_name)
    if not config:
        return 0
    
    # One-time crops
    if not config.is_ongoing:
        if age < config.first_yield_day:
            return 0
        
        # Base yield from watering during bonus window
        bonus_per_day = 2 if is_fertilized else 1
        bonus_days = min(watered_days_in_bonus, age - config.bonus_window_start + 1)
        bonus_yield = min(bonus_days * bonus_per_day, config.max_yield_day - config.first_yield_day + 1)
        
        max_yield = config.max_yield_with_fertilizer if is_fertilized else config.max_yield_without_fertilizer
        return min(1 + bonus_yield, max_yield)
    
    # Ongoing crops (Tomato, Strawberry)
    else:
        # Check if scheduled yield is due
        if age < config.first_yield_day:
            return 0
        
        # Calculate which yield we're on (1-indexed)
        if crop_name == TOMATO:
            yield_number = age - config.first_yield_day + 1
        else:  # STRAWBERRY - yields every other day
            yield_number = (age - config.first_yield_day) // 2 + 1
        
        if yield_number > config.total_yields or yield_number <= 0:
            return 0
        
        # Already harvested this yield
        if yield_so_far >= yield_number:
            return 0
        
        # Base yield is 1, doubled if fertilized and watered
        base_yield = 2 if is_fertilized else 1
        return min(base_yield, config.max_yield_with_fertilizer - yield_so_far)


def get_remaining_lifespan(crop_name: str, age: int, yield_units: int) -> int:
    """
    Get the remaining lifespan in turns for a crop before it becomes a weed.
    Returns -1 if the crop is ongoing and not at max lifespan yet.
    """
    config = get_crop_config(crop_name)
    if not config:
        return -1
    
    if config.is_ongoing:
        # Check if all scheduled yields have been produced
        if age >= config.max_yield_day:
            # Decay starts, reduce by 1 every other turn
            return 2  # Two turns to decay completely
        return -1
    else:
        # One-time crops: max_lifespan is max_yield_day + 1 day
        max_lifespan = config.max_yield_day + 1
        if age >= max_lifespan:
            return 2  # Two turns to decay completely
        return -1


def should_water(crop_name: str, watered_today: bool, consecutive_unwatered: int) -> bool:
    """
    Determine if a crop needs watering.
    
    A crop must be watered every other day at minimum.
    New seeds start with consecutive_unwatered = 1 (planting day counts as missed).
    """
    if watered_today:
        return False
    return consecutive_unwatered >= 1  # Water if not watered yesterday