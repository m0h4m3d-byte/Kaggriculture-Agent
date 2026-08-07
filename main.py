"""
main.py - Kaggriculture Agent (Simplified)
Uses raw observation directly for maximum reliability.
"""

from typing import Dict, Any
from constants import WHEAT, PASS, NORTH, SOUTH, EAST, WEST


class KaggricultureAgent:
    """
    Simple agent that works with raw observations.
    """
    
    def __init__(self):
        self.planted_day = -1
        self.has_planted = False
        self.target_x = 4
        self.target_y = 4
    
    def __call__(self, obs: Dict[str, Any]) -> Dict[str, Any]:
        """Main agent logic using raw observation."""
        
        # Get player info
        player = obs.get("player", 0)
        farms = obs.get("farms", [{}, {}])
        private = obs.get("private", {})
        
        # My farm
        me = farms[player]
        money = me.get("money", 0)
        tiles = me.get("tiles", [])
        farmer = me.get("farmer", [0, 0])
        fx, fy = farmer[0], farmer[1]
        
        # Private state
        shed = private.get("shed", {})
        seeds = private.get("seeds", {})
        
        # Market actions
        market_actions = []
        
        # Buy wheat seeds if we have none and have money
        if seeds.get(WHEAT, 0) == 0 and money >= 10:
            market_actions.append(["BUY_SEED", WHEAT, 1])
        
        # Sell wheat from shed
        wheat_in_shed = shed.get(WHEAT, 0)
        if wheat_in_shed > 0:
            market_actions.append(["SELL", WHEAT, wheat_in_shed])
        
        # Get current tile
        if 0 <= fy < len(tiles) and 0 <= fx < len(tiles[0]):
            tile = tiles[fy][fx]
        else:
            tile = None
        
        # --- Decision Logic ---
        
        # If tile is empty and we have seeds -> PLANT
        if tile is None and seeds.get(WHEAT, 0) > 0:
            return {
                "farmer": ["PLANT", WHEAT],
                "hands": [],
                "market": market_actions
            }
        
        # If tile is a plant -> manage it
        if isinstance(tile, dict) and tile.get("kind") == "PLANT":
            crop = tile.get("crop", "")
            planted_day = tile.get("planted_day", 0)
            day = obs.get("day", 0)
            age = day - planted_day
            watered_today = tile.get("watered_today", False)
            yield_units = tile.get("yield_units", 0)
            
            # HARVEST if ready (wheat ready at age >= 2)
            if crop == WHEAT and age >= 2 and yield_units > 0:
                return {
                    "farmer": ["HARVEST"],
                    "hands": [],
                    "market": market_actions
                }
            
            # WATER if not watered today
            if not watered_today:
                return {
                    "farmer": ["WATER"],
                    "hands": [],
                    "market": market_actions
                }
        
        # Find empty tile to move to
        target = self.find_empty_tile(tiles, fx, fy)
        if target:
            tx, ty = target
            direction = self.get_direction(fx, fy, tx, ty)
            if direction:
                return {
                    "farmer": [direction],
                    "hands": [],
                    "market": market_actions
                }
        
        # Default: PASS
        return {
            "farmer": ["PASS"],
            "hands": [],
            "market": market_actions
        }
    
    def find_empty_tile(self, tiles, fx, fy):
        """Find nearest empty tile."""
        height = len(tiles)
        width = len(tiles[0]) if height > 0 else 0
        
        for radius in range(1, 10):
            for dx in range(-radius, radius + 1):
                for dy in range(-radius, radius + 1):
                    x, y = fx + dx, fy + dy
                    if 0 <= x < width and 0 <= y < height:
                        if tiles[y][x] is None:
                            return (x, y)
        return None
    
    def get_direction(self, fx, fy, tx, ty):
        """Get direction to move."""
        if fx == tx and fy == ty:
            return None
        
        dx = tx - fx
        dy = ty - fy
        
        if abs(dx) >= abs(dy):
            return EAST if dx > 0 else WEST
        else:
            return SOUTH if dy > 0 else NORTH


# Create agent instance
agent = KaggricultureAgent()


def agent_function(obs: Dict[str, Any]) -> Dict[str, Any]:
    """Wrapper function for the environment."""
    return agent(obs)