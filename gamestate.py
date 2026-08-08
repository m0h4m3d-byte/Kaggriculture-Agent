"""
gamestate.py

GameState - The single source of truth for all agent observations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple, Union

from constants import (
    CARROT, COOP, COW, CROPS, EGG, FERTILIZER, GOOSE,
    LOCKED, MELON, MILK, NW, NE, PASTURE, PLANT,
    SE, SHEEP, STRAWBERRY, SW, TOMATO, WEED, WHEAT, WOOL,
    DEFAULT_BOARD_SIZE, DEFAULT_TURNS_PER_DAY,
)


Position = Tuple[int, int]
Quadrant = str
ShopName = str
ResourceName = str
CropName = str
AnimalName = str


# ============================================================
# Tile Types
# ============================================================

@dataclass(slots=True)
class Tile:
    """Base tile representation."""
    x: int
    y: int
    kind: str  # "EMPTY", "LOCKED", "WEED", "PLANT", "COOP", "PASTURE"
    crop: Optional[CropName] = None
    planted_day: int = -1
    yield_units: int = 0
    max_lifespan_step: int = -1
    fertilized_until_day: int = -1
    watered_today: bool = False
    consecutive_unwatered: int = 0
    # Animal fields
    structure_kind: Optional[str] = None
    placed_day: int = -1
    animal: Optional[AnimalName] = None
    consecutive_unfed: int = 0
    pending_care_bonus: int = 0
    fed_today: bool = False
    cared_today: bool = False
    fertilizer_available: bool = False

    @property
    def is_locked(self) -> bool:
        return self.kind == "LOCKED"

    @property
    def is_empty(self) -> bool:
        return self.kind == "EMPTY"

    @property
    def is_weed(self) -> bool:
        return self.kind == "WEED"

    @property
    def is_plant(self) -> bool:
        return self.kind == "PLANT"

    @property
    def is_animal(self) -> bool:
        return self.kind in ("COOP", "PASTURE") and self.animal is not None

    @property
    def is_coop(self) -> bool:
        return self.kind == "COOP"

    @property
    def is_pasture(self) -> bool:
        return self.kind == "PASTURE"

    @property
    def is_structure(self) -> bool:
        return self.kind in ("COOP", "PASTURE")

    @property
    def is_occupied(self) -> bool:
        return self.is_plant or self.is_animal or self.is_weed or self.is_structure

    @property
    def is_passable(self) -> bool:
        return True

    @property
    def is_actionable(self) -> bool:
        return not self.is_locked

    @property
    def age(self, current_day: int) -> int:
        if self.is_plant:
            return current_day - self.planted_day
        if self.is_animal:
            return current_day - self.placed_day
        return 0

    @property
    def is_one_time(self) -> bool:
        return self.is_plant and self.crop in (WHEAT, CARROT, MELON)

    @property
    def is_ongoing(self) -> bool:
        return self.is_plant and self.crop in (TOMATO, STRAWBERRY)

    @property
    def is_fertilized(self) -> bool:
        return self.is_plant and self.fertilized_until_day >= 0

    @property
    def has_yield(self) -> bool:
        return self.yield_units > 0

    @property
    def has_fertilizer(self) -> bool:
        return self.fertilizer_available

    @property
    def has_animal(self) -> bool:
        return self.animal is not None

    @property
    def is_fed(self) -> bool:
        return self.fed_today

    @property
    def is_cared(self) -> bool:
        return self.cared_today


# ============================================================
# Factory Functions for Tiles
# ============================================================

def empty_tile(x: int, y: int) -> Tile:
    return Tile(x=x, y=y, kind="EMPTY")


def locked_tile(x: int, y: int) -> Tile:
    return Tile(x=x, y=y, kind="LOCKED")


def weed_tile(x: int, y: int) -> Tile:
    return Tile(x=x, y=y, kind="WEED")


def plant_tile(
    x: int,
    y: int,
    crop: CropName,
    planted_day: int,
    yield_units: int = 0,
    max_lifespan_step: int = -1,
    fertilized_until_day: int = -1,
    watered_today: bool = False,
    consecutive_unwatered: int = 0,
) -> Tile:
    return Tile(
        x=x,
        y=y,
        kind="PLANT",
        crop=crop,
        planted_day=planted_day,
        yield_units=yield_units,
        max_lifespan_step=max_lifespan_step,
        fertilized_until_day=fertilized_until_day,
        watered_today=watered_today,
        consecutive_unwatered=consecutive_unwatered,
    )


def animal_tile(
    x: int,
    y: int,
    structure_kind: str,
    placed_day: int,
    yield_units: int = 0,
    consecutive_unfed: int = 0,
    pending_care_bonus: int = 0,
    animal: Optional[AnimalName] = None,
    fed_today: bool = False,
    cared_today: bool = False,
    fertilizer_available: bool = False,
) -> Tile:
    return Tile(
        x=x,
        y=y,
        kind=structure_kind,
        structure_kind=structure_kind,
        placed_day=placed_day,
        yield_units=yield_units,
        consecutive_unfed=consecutive_unfed,
        pending_care_bonus=pending_care_bonus,
        animal=animal,
        fed_today=fed_today,
        cared_today=cared_today,
        fertilizer_available=fertilizer_available,
    )


# ============================================================
# State Classes
# ============================================================

@dataclass(slots=True)
class MarketState:
    inventory: Dict[ResourceName, int]
    prices: Dict[ResourceName, int]

    def get_price(self, resource: ResourceName) -> int:
        return self.prices.get(resource, 0)

    def get_inventory(self, resource: ResourceName) -> int:
        return self.inventory.get(resource, 0)


@dataclass(slots=True)
class TownState:
    unlocked_shops: List[ShopName]

    @property
    def num_shops(self) -> int:
        return len(self.unlocked_shops)


@dataclass(slots=True)
class PrivateState:
    shed: Dict[ResourceName, int]
    seeds: Dict[CropName, int]
    inventories: List[Dict[ResourceName, int]]

    def get_shed_count(self, resource: ResourceName) -> int:
        return self.shed.get(resource, 0)

    def get_seed_count(self, crop: CropName) -> int:
        return self.seeds.get(crop, 0)

    @property
    def total_shed_items(self) -> int:
        return sum(self.shed.values())

    @property
    def total_seeds(self) -> int:
        return sum(self.seeds.values())


@dataclass(slots=True)
class PlayerFarmState:
    money: float
    tiles: List[List[Tile]]
    farmer: Position
    hands: List[Position]
    unlocked_quadrants: List[Quadrant]
    hires_today: int

    @property
    def farmer_x(self) -> int:
        return self.farmer[0]

    @property
    def farmer_y(self) -> int:
        return self.farmer[1]

    @property
    def width(self) -> int:
        return len(self.tiles[0]) if self.tiles else 0

    @property
    def height(self) -> int:
        return len(self.tiles)

    @property
    def num_hands(self) -> int:
        return len(self.hands)

    @property
    def unlocked_count(self) -> int:
        return len(self.unlocked_quadrants)

    @property
    def all_unlocked(self) -> bool:
        return self.unlocked_count == 4

    def get_tile(self, x: int, y: int) -> Optional[Tile]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return None
        return self.tiles[y][x]

    def get_current_tile(self) -> Optional[Tile]:
        return self.get_tile(self.farmer_x, self.farmer_y)

    def is_tile_empty(self, x: int, y: int) -> bool:
        tile = self.get_tile(x, y)
        return tile is not None and tile.is_empty

    def is_tile_plant(self, x: int, y: int) -> bool:
        tile = self.get_tile(x, y)
        return tile is not None and tile.is_plant

    def is_tile_locked(self, x: int, y: int) -> bool:
        tile = self.get_tile(x, y)
        return tile is not None and tile.is_locked

    def is_tile_occupied(self, x: int, y: int) -> bool:
        tile = self.get_tile(x, y)
        return tile is not None and tile.is_occupied

    def iter_tiles(self) -> Iterator[Tuple[int, int, Tile]]:
        for y, row in enumerate(self.tiles):
            for x, tile in enumerate(row):
                yield x, y, tile

    def iter_plants(self) -> Iterator[Tuple[int, int, Tile]]:
        for x, y, tile in self.iter_tiles():
            if tile.is_plant:
                yield x, y, tile

    def iter_empty(self) -> Iterator[Tuple[int, int, Tile]]:
        for x, y, tile in self.iter_tiles():
            if tile.is_empty:
                yield x, y, tile

    def iter_weeds(self) -> Iterator[Tuple[int, int, Tile]]:
        for x, y, tile in self.iter_tiles():
            if tile.is_weed:
                yield x, y, tile

    def iter_animals(self) -> Iterator[Tuple[int, int, Tile]]:
        for x, y, tile in self.iter_tiles():
            if tile.is_animal:
                yield x, y, tile

    def get_plant_count(self) -> int:
        return sum(1 for _, _, _ in self.iter_plants())

    def get_empty_count(self) -> int:
        return sum(1 for _, _, _ in self.iter_empty())

    def get_weed_count(self) -> int:
        return sum(1 for _, _, _ in self.iter_weeds())

    def get_animal_count(self) -> int:
        return sum(1 for _, _, _ in self.iter_animals())


@dataclass(slots=True)
class GameState:
    player: int
    day: int
    hour: int
    step: int
    board_size: int
    turns_per_day: int
    player_state: PlayerFarmState
    enemy_state: PlayerFarmState
    private_state: PrivateState
    market_state: MarketState
    town_state: TownState

    @classmethod
    def from_obs(cls, obs: Dict[str, Any], step: int) -> GameState:
        player = obs.get("player", 0)
        day = obs.get("day", 0)
        hour = obs.get("hour", 0)
        board_size = DEFAULT_BOARD_SIZE
        turns_per_day = DEFAULT_TURNS_PER_DAY

        farms = obs.get("farms", [{}, {}])
        market_data = obs.get("market", {})
        private_data = obs.get("private", {})
        town_data = obs.get("town", {})

        return cls(
            player=player,
            day=day,
            hour=hour,
            step=step,
            board_size=board_size,
            turns_per_day=turns_per_day,
            player_state=cls._parse_farm(farms[player], board_size),
            enemy_state=cls._parse_farm(farms[1 - player], board_size),
            private_state=cls._parse_private(private_data),
            market_state=cls._parse_market(market_data),
            town_state=cls._parse_town(town_data),
        )

    @staticmethod
    def _parse_farm(farm_data: Dict[str, Any], board_size: int) -> PlayerFarmState:
        tiles_raw = farm_data.get("tiles", [])
        tiles = GameState._parse_tiles(tiles_raw, board_size)

        return PlayerFarmState(
            money=farm_data.get("money", 0.0),
            tiles=tiles,
            farmer=tuple(farm_data.get("farmer", [0, 0])),
            hands=[tuple(h) for h in farm_data.get("hands", [])],
            unlocked_quadrants=list(farm_data.get("unlocked_quadrants", [])),
            hires_today=farm_data.get("hires_today", 0),
        )

    @staticmethod
    def _parse_tiles(tiles_raw: List[List[Any]], board_size: int) -> List[List[Tile]]:
        if not tiles_raw:
            return [[locked_tile(x, y) for x in range(board_size)] for y in range(board_size)]

        tiles = []
        for y, row in enumerate(tiles_raw):
            tile_row = []
            for x, tile_data in enumerate(row):
                if tile_data is None:
                    tile_row.append(empty_tile(x, y))
                elif tile_data == LOCKED:
                    tile_row.append(locked_tile(x, y))
                elif isinstance(tile_data, dict):
                    kind = tile_data.get("kind", "")
                    if kind == WEED:
                        tile_row.append(weed_tile(x, y))
                    elif kind == PLANT:
                        tile_row.append(plant_tile(
                            x=x,
                            y=y,
                            crop=tile_data.get("crop", ""),
                            planted_day=tile_data.get("planted_day", 0),
                            yield_units=tile_data.get("yield_units", 0),
                            max_lifespan_step=tile_data.get("max_lifespan_step", -1),
                            fertilized_until_day=tile_data.get("fertilized_until_day", -1),
                            watered_today=tile_data.get("watered_today", False),
                            consecutive_unwatered=tile_data.get("consecutive_unwatered", 0),
                        ))
                    elif kind in (COOP, PASTURE):
                        tile_row.append(animal_tile(
                            x=x,
                            y=y,
                            structure_kind=kind,
                            placed_day=tile_data.get("placed_day", 0),
                            yield_units=tile_data.get("yield_units", 0),
                            consecutive_unfed=tile_data.get("consecutive_unfed", 0),
                            pending_care_bonus=tile_data.get("pending_care_bonus", 0),
                            animal=tile_data.get("animal"),
                            fed_today=tile_data.get("fed_today", False),
                            cared_today=tile_data.get("cared_today", False),
                            fertilizer_available=tile_data.get("fertilizer_available", False),
                        ))
                    else:
                        tile_row.append(empty_tile(x, y))
                else:
                    tile_row.append(empty_tile(x, y))
            tiles.append(tile_row)
        return tiles

    @staticmethod
    def _parse_private(private_data: Dict[str, Any]) -> PrivateState:
        return PrivateState(
            shed=dict(private_data.get("shed", {})),
            seeds=dict(private_data.get("seeds", {})),
            inventories=[dict(inv) for inv in private_data.get("inventories", [])],
        )

    @staticmethod
    def _parse_market(market_data: Dict[str, Any]) -> MarketState:
        return MarketState(
            inventory=dict(market_data.get("inventory", {})),
            prices=dict(market_data.get("prices", {})),
        )

    @staticmethod
    def _parse_town(town_data: Dict[str, Any]) -> TownState:
        return TownState(
            unlocked_shops=list(town_data.get("unlocked_shops", [])),
        )

    # ============================================================
    # Convenience Properties
    # ============================================================

    @property
    def money(self) -> float:
        return self.player_state.money

    @property
    def enemy_money(self) -> float:
        return self.enemy_state.money

    @property
    def farmer_pos(self) -> Position:
        return self.player_state.farmer

    @property
    def farmer_x(self) -> int:
        return self.player_state.farmer_x

    @property
    def farmer_y(self) -> int:
        return self.player_state.farmer_y

    @property
    def tiles(self) -> List[List[Tile]]:
        return self.player_state.tiles

    @property
    def enemy_tiles(self) -> List[List[Tile]]:
        return self.enemy_state.tiles

    @property
    def unlocked_quadrants(self) -> List[Quadrant]:
        return self.player_state.unlocked_quadrants

    @property
    def enemy_unlocked_quadrants(self) -> List[Quadrant]:
        return self.enemy_state.unlocked_quadrants

    @property
    def hires_today(self) -> int:
        return self.player_state.hires_today

    @property
    def hands(self) -> List[Position]:
        return self.player_state.hands

    @property
    def enemy_hires_today(self) -> int:
        return self.enemy_state.hires_today

    @property
    def width(self) -> int:
        return self.player_state.width

    @property
    def height(self) -> int:
        return self.player_state.height

    @property
    def prices(self) -> Dict[ResourceName, int]:
        return self.market_state.prices

    @property
    def market_inventory(self) -> Dict[ResourceName, int]:
        return self.market_state.inventory

    @property
    def seeds(self) -> Dict[CropName, int]:
        return self.private_state.seeds

    @property
    def shed(self) -> Dict[ResourceName, int]:
        return self.private_state.shed

    @property
    def inventories(self) -> List[Dict[ResourceName, int]]:
        return self.private_state.inventories

    @property
    def unlocked_shops(self) -> List[ShopName]:
        return self.town_state.unlocked_shops

    @property
    def num_shops(self) -> int:
        return self.town_state.num_shops

    @property
    def enemy(self) -> int:
        return 1 - self.player

    @property
    def is_player_zero(self) -> bool:
        return self.player == 0

    @property
    def is_player_one(self) -> bool:
        return self.player == 1

    # ============================================================
    # Tile Access Methods
    # ============================================================

    def get_current_tile(self) -> Optional[Tile]:
        return self.player_state.get_current_tile()

    def get_tile(self, x: int, y: int) -> Optional[Tile]:
        return self.player_state.get_tile(x, y)

    def get_enemy_tile(self, x: int, y: int) -> Optional[Tile]:
        return self.enemy_state.get_tile(x, y)

    def is_tile_empty(self, x: int, y: int) -> bool:
        return self.player_state.is_tile_empty(x, y)

    def is_tile_plant(self, x: int, y: int) -> bool:
        return self.player_state.is_tile_plant(x, y)

    def is_tile_locked(self, x: int, y: int) -> bool:
        return self.player_state.is_tile_locked(x, y)

    def is_tile_occupied(self, x: int, y: int) -> bool:
        return self.player_state.is_tile_occupied(x, y)

    def is_enemy_tile_empty(self, x: int, y: int) -> bool:
        return self.enemy_state.is_tile_empty(x, y)

    def is_enemy_tile_plant(self, x: int, y: int) -> bool:
        return self.enemy_state.is_tile_plant(x, y)

    def is_enemy_tile_locked(self, x: int, y: int) -> bool:
        return self.enemy_state.is_tile_locked(x, y)

    # ============================================================
    # Iteration Methods
    # ============================================================

    def iter_tiles(self) -> Iterator[Tuple[int, int, Tile]]:
        return self.player_state.iter_tiles()

    def iter_plants(self) -> Iterator[Tuple[int, int, Tile]]:
        return self.player_state.iter_plants()

    def iter_empty(self) -> Iterator[Tuple[int, int, Tile]]:
        return self.player_state.iter_empty()

    def iter_weeds(self) -> Iterator[Tuple[int, int, Tile]]:
        return self.player_state.iter_weeds()

    def iter_animals(self) -> Iterator[Tuple[int, int, Tile]]:
        return self.player_state.iter_animals()

    def iter_enemy_tiles(self) -> Iterator[Tuple[int, int, Tile]]:
        return self.enemy_state.iter_tiles()

    def iter_enemy_plants(self) -> Iterator[Tuple[int, int, Tile]]:
        return self.enemy_state.iter_plants()

    # ============================================================
    # Count Methods
    # ============================================================

    def get_plant_count(self) -> int:
        return self.player_state.get_plant_count()

    def get_empty_count(self) -> int:
        return self.player_state.get_empty_count()

    def get_weed_count(self) -> int:
        return self.player_state.get_weed_count()

    def get_animal_count(self) -> int:
        return self.player_state.get_animal_count()

    def get_enemy_plant_count(self) -> int:
        return self.enemy_state.get_plant_count()

    def get_enemy_empty_count(self) -> int:
        return self.enemy_state.get_empty_count()

    # ============================================================
    # Market Helper Methods
    # ============================================================

    def get_price(self, resource: ResourceName) -> int:
        return self.market_state.get_price(resource)

    def get_market_inventory(self, resource: ResourceName) -> int:
        return self.market_state.get_inventory(resource)

    def get_shed_count(self, resource: ResourceName) -> int:
        return self.private_state.get_shed_count(resource)

    def get_seed_count(self, crop: CropName) -> int:
        return self.private_state.get_seed_count(crop)

    def has_seed(self, crop: CropName) -> bool:
        return self.get_seed_count(crop) > 0

    def has_item(self, resource: ResourceName) -> bool:
        return self.get_shed_count(resource) > 0

    def is_inside_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    # ============================================================
    # Shed Helpers
    # ============================================================

    @property
    def shed_tiles(self) -> List[Position]:
        """The four center tiles orthogonally adjacent to the shed."""
        half = self.board_size // 2
        return [(half - 1, half - 1), (half, half - 1), (half - 1, half), (half, half)]

    def is_shed_adjacent(self, pos: Position) -> bool:
        """True if `pos` is one of the shed-adjacent center tiles."""
        return tuple(pos) in self.shed_tiles