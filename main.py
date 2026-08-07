"""
main.py - Kaggriculture Agent (Version 4.0)
Simple and effective - focus on wheat production only.
No land buying, no hiring, just efficient farming.
"""

from typing import Dict, Any
from constants import WHEAT


class KaggricultureAgent:
    """
    Simple wheat farmer that focuses on continuous production.
    """
    
    def __init__(self):
        self.day = 0
        self.money = 3000
        self.wheat_planted = 0
        self.wheat_harvested = 0
        self.has_bought_seeds = False
        
    def __call__(self, obs: Dict[str, Any]) -> Dict[str, Any]:
        """Main agent logic - focus on wheat only."""
        player = obs.get("player", 0)
        farms = obs.get("farms", [{}, {}])
        private = obs.get("private", {})
        self.day = obs.get("day", 0)
        
        me = farms[player]
        self.money = me.get("money", 0)
        tiles = me.get("tiles", [])
        farmer = me.get("farmer", [0, 0])
        fx, fy = farmer[0], farmer[1]
        
        shed = private.get("shed", {})
        seeds = private.get("seeds", {})
        
        # --- MARKET ACTIONS ---
        market_actions = []
        
        # 1. Buy wheat seeds (keep 5-10 seeds always)
        seed_count = seeds.get(WHEAT, 0)
        if seed_count < 10 and self.money >= 10 * 5:
            # Buy enough to reach 10 seeds
            amount = min(10 - seed_count, 5)
            market_actions.append(["BUY_SEED", WHEAT, amount])
        
        # 2. Sell wheat when price is good
        wheat_in_shed = shed.get(WHEAT, 0)
        if wheat_in_shed > 0:
            price = obs.get("market", {}).get("prices", {}).get(WHEAT, 25)
            if self.should_sell_wheat(price, wheat_in_shed):
                # Sell all wheat
                market_actions.append(["SELL", WHEAT, wheat_in_shed])
        
        # --- GET CURRENT TILE ---
        if 0 <= fy < len(tiles) and 0 <= fx < len(tiles[0]):
            tile = tiles[fy][fx]
        else:
            tile = None
        
        # --- PLANT WHEAT ---
        if tile is None and seeds.get(WHEAT, 0) > 0:
            self.wheat_planted += 1
            return {
                "farmer": ["PLANT", WHEAT],
                "hands": [],
                "market": market_actions
            }
        
        # --- MANAGE WHEAT PLANT ---
        if isinstance(tile, dict) and tile.get("kind") == "PLANT":
            crop = tile.get("crop", "")
            if crop == WHEAT:
                planted_day = tile.get("planted_day", 0)
                age = self.day - planted_day
                watered_today = tile.get("watered_today", False)
                yield_units = tile.get("yield_units", 0)
                consecutive_unwatered = tile.get("consecutive_unwatered", 0)
                
                # HARVEST if ready (wheat ready at day 2+)
                if age >= 2 and yield_units > 0:
                    self.wheat_harvested += yield_units
                    return {
                        "farmer": ["HARVEST"],
                        "hands": [],
                        "market": market_actions
                    }
                
                # WATER if not watered today (critical!)
                if not watered_today:
                    return {
                        "farmer": ["WATER"],
                        "hands": [],
                        "market": market_actions
                    }
        
        # --- MOVE TO EMPTY TILE ---
        # Find nearest empty tile
        target = self.find_empty_tile(tiles, fx, fy)
        if target:
            direction = self.get_direction(fx, fy, target[0], target[1])
            if direction:
                return {
                    "farmer": [direction],
                    "hands": [],
                    "market": market_actions
                }
        
        # --- PASS ---
        return {
            "farmer": ["PASS"],
            "hands": [],
            "market": market_actions
        }
    
    def should_sell_wheat(self, price: int, amount: int) -> bool:
        """Decide when to sell wheat."""
        # Sell if:
        # 1. Price is good (> $30)
        # 2. We have a lot (> 10 units)
        # 3. It's late game (day > 20)
        # 4. Need money for seeds
        if price > 30:
            return True
        if amount > 10:
            return True
        if self.day > 20:
            return True
        if self.money < 50:  # Need money for seeds
            return True
        return False
    
    def find_empty_tile(self, tiles, fx, fy):
        """Find the nearest empty tile."""
        height = len(tiles)
        width = len(tiles[0]) if height > 0 else 0
        
        # Search in expanding spiral
        for radius in range(1, 10):
            for dx in range(-radius, radius + 1):
                for dy in range(-radius, radius + 1):
                    # Only check border of square
                    if abs(dx) != radius and abs(dy) != radius:
                        continue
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
            return "EAST" if dx > 0 else "WEST"
        else:
            return "SOUTH" if dy > 0 else "NORTH"


# Create agent instance
agent = KaggricultureAgent()


def agent_function(obs: Dict[str, Any]) -> Dict[str, Any]:
    """Wrapper function for the environment."""
    return agent(obs)