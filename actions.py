"""
actions.py

Action system for the Kaggriculture Agent.
Provides a clean builder pattern for constructing farmer and market actions.
"""

from typing import List, Dict, Any, Optional, Union
from constants import (
    PASS, NORTH, SOUTH, EAST, WEST,
    PLANT_ACTION, WATER, HARVEST, FERTILIZE, DIG,
    PICKUP, DROP, PLACE,
    FEED, CARE, COLLECT_FERTILIZER,
    BUILD_COOP, BUILD_PASTURE,
    BUY_SEED, BUY_ANIMAL, BUY_PRODUCT,
    SELL, HIRE, BUY_LAND,
    CROPS, ANIMALS, PRODUCTS
)


class FarmerAction:
    """Represents a single farmer or farm hand action."""
    
    def __init__(self, action_type: str, *args):
        self.action_type = action_type
        self.args = args
    
    def to_list(self) -> List[Any]:
        """Convert to the format expected by the environment."""
        return [self.action_type] + list(self.args)
    
    def __repr__(self) -> str:
        return f"FarmerAction({self.action_type}, {self.args})"


class MarketAction:
    """Represents a single market action."""
    
    def __init__(self, action_type: str, item: str = "", quantity: int = 1):
        self.action_type = action_type
        self.item = item
        self.quantity = quantity
    
    def to_list(self) -> List[Any]:
        """Convert to the format expected by the environment."""
        if self.action_type in (HIRE, BUY_LAND):
            return [self.action_type]
        return [self.action_type, self.item, self.quantity]
    
    def __repr__(self) -> str:
        return f"MarketAction({self.action_type}, {self.item}, {self.quantity})"


class ActionBuilder:
    """
    Builder for farmer/farm hand actions.
    Provides a clean, type-safe interface for constructing actions.
    """
    
    @staticmethod
    def pass_action() -> FarmerAction:
        """Do nothing this turn."""
        return FarmerAction(PASS)
    
    # Movement actions
    @staticmethod
    def move_north() -> FarmerAction:
        return FarmerAction(NORTH)
    
    @staticmethod
    def move_south() -> FarmerAction:
        return FarmerAction(SOUTH)
    
    @staticmethod
    def move_east() -> FarmerAction:
        return FarmerAction(EAST)
    
    @staticmethod
    def move_west() -> FarmerAction:
        return FarmerAction(WEST)
    
    # Plant actions
    @staticmethod
    def plant(crop: str) -> FarmerAction:
        """Plant a crop seed on the current tile."""
        assert crop in CROPS, f"Invalid crop: {crop}"
        return FarmerAction(PLANT_ACTION, crop)
    
    @staticmethod
    def water() -> FarmerAction:
        """Water the plant on the current tile."""
        return FarmerAction(WATER)
    
    @staticmethod
    def harvest() -> FarmerAction:
        """Harvest the plant on the current tile."""
        return FarmerAction(HARVEST)
    
    @staticmethod
    def fertilize() -> FarmerAction:
        """Fertilize the plant on the current tile."""
        return FarmerAction(FERTILIZE)
    
    @staticmethod
    def dig() -> FarmerAction:
        """Dig up a plant, weed, or empty structure."""
        return FarmerAction(DIG)
    
    # Shed actions
    @staticmethod
    def pickup(item: str, quantity: int = 1) -> FarmerAction:
        """Pick up items from the shed."""
        return FarmerAction(PICKUP, item, quantity)
    
    @staticmethod
    def drop() -> FarmerAction:
        """Drop all items into the shed."""
        return FarmerAction(DROP)
    
    @staticmethod
    def place(item: str, quantity: int = 1) -> FarmerAction:
        """Place an animal on a structure or drop items in shed."""
        return FarmerAction(PLACE, item, quantity)
    
    # Animal actions
    @staticmethod
    def feed() -> FarmerAction:
        """Feed an animal on the current tile."""
        return FarmerAction(FEED)
    
    @staticmethod
    def care() -> FarmerAction:
        """Care for an animal on the current tile."""
        return FarmerAction(CARE)
    
    @staticmethod
    def collect_fertilizer() -> FarmerAction:
        """Collect fertilizer from an animal."""
        return FarmerAction(COLLECT_FERTILIZER)
    
    # Structure actions
    @staticmethod
    def build_coop() -> FarmerAction:
        """Build a coop on the current tile."""
        return FarmerAction(BUILD_COOP)
    
    @staticmethod
    def build_pasture() -> FarmerAction:
        """Build a pasture on the current tile."""
        return FarmerAction(BUILD_PASTURE)


class MarketBuilder:
    """
    Builder for market actions.
    Provides a clean, type-safe interface for constructing market orders.
    """
    
    @staticmethod
    def buy_seed(crop: str, quantity: int = 1) -> MarketAction:
        """Buy crop seeds from the market."""
        assert crop in CROPS, f"Invalid crop: {crop}"
        return MarketAction(BUY_SEED, crop, quantity)
    
    @staticmethod
    def buy_animal(animal: str, quantity: int = 1) -> MarketAction:
        """Buy an animal from the market."""
        assert animal in ANIMALS, f"Invalid animal: {animal}"
        return MarketAction(BUY_ANIMAL, animal, quantity)
    
    @staticmethod
    def buy_product(product: str, quantity: int = 1) -> MarketAction:
        """Buy a product from the market (only WHEAT and FERTILIZER)."""
        assert product in PRODUCTS, f"Invalid product: {product}"
        return MarketAction(BUY_PRODUCT, product, quantity)
    
    @staticmethod
    def sell(item: str, quantity: int = 1) -> MarketAction:
        """Sell an item to the market."""
        # Can sell any product
        return MarketAction(SELL, item, quantity)
    
    @staticmethod
    def hire() -> MarketAction:
        """Hire a farm hand for the day."""
        return MarketAction(HIRE)
    
    @staticmethod
    def buy_land() -> MarketAction:
        """Buy a new quadrant of land."""
        return MarketAction(BUY_LAND)


def create_response(
    farmer_action: FarmerAction,
    hand_actions: Optional[List[FarmerAction]] = None,
    market_actions: Optional[List[MarketAction]] = None
) -> Dict[str, Any]:
    """
    Create a properly formatted response for the environment.
    
    Args:
        farmer_action: The main farmer's action
        hand_actions: List of actions for hired farm hands (in order)
        market_actions: List of market orders (max 10)
    
    Returns:
        Dictionary formatted for the environment
    """
    return {
        "farmer": farmer_action.to_list(),
        "hands": [action.to_list() for action in (hand_actions or [])],
        "market": [action.to_list() for action in (market_actions or [])]
    }


def pass_response() -> Dict[str, Any]:
    """Create a response that does nothing."""
    return create_response(ActionBuilder.pass_action())