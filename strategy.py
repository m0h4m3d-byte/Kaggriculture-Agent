"""
strategy.py - High-level strategy decisions.
"""

from typing import Dict, Any, List, Optional
from constants import WHEAT, CARROT, TOMATO


class StrategyEngine:
    """
    Strategic decision engine for the agent.
    """
    
    def __init__(self):
        self.day = 0
        self.phase = "EARLY"
        self.strategy = "BALANCED"
        
    def update_phase(self, day: int, money: float, total_profit: float):
        """Update game phase based on current state."""
        self.day = day
        
        if day < 10:
            self.phase = "EARLY"
            self.strategy = "BUILD_BASE"
        elif day < 20:
            if total_profit > 200:
                self.phase = "MID"
                self.strategy = "EXPAND"
            else:
                self.phase = "MID"
                self.strategy = "CATCH_UP"
        else:
            if total_profit > 400:
                self.phase = "LATE"
                self.strategy = "MAXIMIZE"
            else:
                self.phase = "LATE"
                self.strategy = "SALVAGE"
    
    def get_plant_priority(self) -> List[str]:
        """Get crop planting priority based on strategy."""
        if self.strategy == "BUILD_BASE":
            return [WHEAT]  # Focus on reliable crop
        elif self.strategy == "EXPAND":
            return [WHEAT, CARROT]  # Diversify
        elif self.strategy == "CATCH_UP":
            return [WHEAT, CARROT]  # Try to catch up
        elif self.strategy == "MAXIMIZE":
            return [WHEAT, CARROT]  # Maximize all
        else:  # SALVAGE
            return [WHEAT]  # Focus on quick returns
    
    def get_sell_threshold(self, item: str) -> int:
        """Get sell threshold based on strategy."""
        if self.strategy == "BUILD_BASE":
            return 35  # Higher threshold
        elif self.strategy == "EXPAND":
            return 30  # Balanced
        elif self.strategy == "MAXIMIZE":
            return 25  # Lower threshold (sell everything)
        else:
            return 30  # Default
    
    def get_expansion_threshold(self) -> int:
        """Get profit threshold for expansion."""
        if self.strategy == "BUILD_BASE":
            return 500  # Don't expand yet
        elif self.strategy == "EXPAND":
            return 200  # Expand if profitable
        elif self.strategy == "MAXIMIZE":
            return 100  # Expand aggressively
        else:
            return 300  # Default
    
    def should_use_fertilizer(self, total_profit: float) -> bool:
        """Decide if we should use fertilizer."""
        if total_profit < 100:
            return False
        if self.strategy in ["MAXIMIZE", "EXPAND"]:
            return True
        return False


# Global instance
strategy = StrategyEngine()