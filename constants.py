"""
constants.py

Global constants used across the Kaggriculture Agent.

This module is the single source of truth for all game constants.
"""

# ============================================================
# Crops
# ============================================================

WHEAT = "WHEAT"
CARROT = "CARROT"
TOMATO = "TOMATO"
STRAWBERRY = "STRAWBERRY"
MELON = "MELON"

CROPS = (
    WHEAT,
    CARROT,
    TOMATO,
    STRAWBERRY,
    MELON,
)

# ============================================================
# Animals
# ============================================================

GOOSE = "GOOSE"
COW = "COW"
SHEEP = "SHEEP"

ANIMALS = (
    GOOSE,
    COW,
    SHEEP,
)

# ============================================================
# Products
# ============================================================

EGG = "EGG"
MILK = "MILK"
WOOL = "WOOL"
FERTILIZER = "FERTILIZER"

PRODUCTS = (
    WHEAT,
    CARROT,
    TOMATO,
    STRAWBERRY,
    MELON,
    EGG,
    MILK,
    WOOL,
    FERTILIZER,
)

# ============================================================
# Structures
# ============================================================

COOP = "COOP"
PASTURE = "PASTURE"

STRUCTURES = (
    COOP,
    PASTURE,
)

# Fixed market price to buy one animal (Object Types table).
ANIMAL_COST = {
    GOOSE: 300,
    COW: 400,
    SHEEP: 500,
}

# Which structure each animal needs.
ANIMAL_STRUCTURE = {
    GOOSE: COOP,
    COW: PASTURE,
    SHEEP: PASTURE,
}

# Which product each animal produces.
ANIMAL_PRODUCT = {
    GOOSE: EGG,
    COW: MILK,
    SHEEP: WOOL,
}

# Product base prices (used for sell timing on gluts).
PRODUCT_BASE = {
    EGG: 50,
    MILK: 160,
    WOOL: 200,
    FERTILIZER: 100,
}

# ============================================================
# Tile Types
# ============================================================

PLANT = "PLANT"
WEED = "WEED"
LOCKED = "LOCKED"

TILE_KINDS = (
    PLANT,
    WEED,
    COOP,
    PASTURE,
)

# ============================================================
# Farmer Actions
# ============================================================

PASS = "PASS"

NORTH = "NORTH"
SOUTH = "SOUTH"
EAST = "EAST"
WEST = "WEST"

MOVE_ACTIONS = (
    NORTH,
    SOUTH,
    EAST,
    WEST,
)

PLANT_ACTION = "PLANT"
WATER = "WATER"
HARVEST = "HARVEST"
FERTILIZE = "FERTILIZE"
DIG = "DIG"

PICKUP = "PICKUP"
DROP = "DROP"
PLACE = "PLACE"

FEED = "FEED"
CARE = "CARE"
COLLECT_FERTILIZER = "COLLECT_FERTILIZER"

BUILD_COOP = "BUILD_COOP"
BUILD_PASTURE = "BUILD_PASTURE"

FARMER_ACTIONS = (
    PASS,
    NORTH,
    SOUTH,
    EAST,
    WEST,
    PLANT_ACTION,
    WATER,
    HARVEST,
    FERTILIZE,
    DIG,
    PICKUP,
    DROP,
    PLACE,
    FEED,
    CARE,
    COLLECT_FERTILIZER,
    BUILD_COOP,
    BUILD_PASTURE,
)

# ============================================================
# Market Actions
# ============================================================

BUY_SEED = "BUY_SEED"
BUY_ANIMAL = "BUY_ANIMAL"
BUY_PRODUCT = "BUY_PRODUCT"
SELL = "SELL"
HIRE = "HIRE"
BUY_LAND = "BUY_LAND"

MARKET_ACTIONS = (
    BUY_SEED,
    BUY_ANIMAL,
    BUY_PRODUCT,
    SELL,
    HIRE,
    BUY_LAND,
)

# ============================================================
# Directions
# ============================================================

DIRECTIONS = (
    NORTH,
    SOUTH,
    EAST,
    WEST,
)

# ============================================================
# Quadrants
# ============================================================

NW = "NW"
NE = "NE"
SW = "SW"
SE = "SE"

QUADRANTS = (
    NW,
    NE,
    SW,
    SE,
)

# ============================================================
# Town Shops
# ============================================================

BAKERY = "BAKERY"
PIZZA_SHOP = "PIZZA_SHOP"
BRUNCH_SPOT = "BRUNCH_SPOT"
YARN_STORE = "YARN_STORE"
ICE_CREAM_SHOP = "ICE_CREAM_SHOP"
PET_CAFE = "PET_CAFE"
SMOOTHIE_SHOP = "SMOOTHIE_SHOP"
FARMERS_MARKET = "FARMERS_MARKET"

SHOPS = (
    BAKERY,
    PIZZA_SHOP,
    BRUNCH_SPOT,
    YARN_STORE,
    ICE_CREAM_SHOP,
    PET_CAFE,
    SMOOTHIE_SHOP,
    FARMERS_MARKET,
)

# ============================================================
# Observation Keys
# ============================================================

PLAYER = "player"
DAY = "day"
HOUR = "hour"

FARMS = "farms"
MARKET = "market"
PRIVATE = "private"
TOWN = "town"

MONEY = "money"
TILES = "tiles"
FARMER = "farmer"
HANDS = "hands"
UNLOCKED_QUADRANTS = "unlocked_quadrants"

SHED = "shed"
SEEDS = "seeds"
INVENTORIES = "inventories"

PRICES = "prices"
INVENTORY = "inventory"

# ============================================================
# Tile Dictionary Keys
# ============================================================

KIND = "kind"
CROP = "crop"
ANIMAL = "animal"

PLANTED_DAY = "planted_day"
PLACED_DAY = "placed_day"

WATERED_TODAY = "watered_today"
FED_TODAY = "fed_today"
CARED_TODAY = "cared_today"

CONSECUTIVE_UNWATERED = "consecutive_unwatered"
CONSECUTIVE_UNFED = "consecutive_unfed"

YIELD_UNITS = "yield_units"
MAX_LIFESPAN_STEP = "max_lifespan_step"

FERTILIZED_UNTIL_DAY = "fertilized_until_day"
FERTILIZER_AVAILABLE = "fertilizer_available"

PENDING_CARE_BONUS = "pending_care_bonus"

# ============================================================
# Default Environment Configuration
# ============================================================

DEFAULT_BOARD_SIZE = 10
DEFAULT_TURNS_PER_DAY = 24
DEFAULT_SEASON_DAYS = 30
DEFAULT_EPISODE_STEPS = 720

DEFAULT_STARTING_MONEY = 3000

DEFAULT_SHED_CAPACITY = 100

DEFAULT_MAX_MARKET_ORDERS = 10

# Animal price gates and cash buffer (used by market.py).
# Milk and wool prices below these levels make an animal purchase not worth it.
MILK_PRICE_THRESHOLD = 100
WOOL_PRICE_THRESHOLD = 100
# Operating cash kept on top of an animal's price before buying it.
ANIMAL_CASH_BUFFER = 100

DEFAULT_WEED_SPAWN_CHANCE = 0.005

DEFAULT_TOWN_UNLOCK_INTERVAL = 3
DEFAULT_TOWN_SHOP_INTERVAL = 4
DEFAULT_TOWN_CENTER_INTERVAL = 12

# ============================================================
# Collections
# ============================================================

ALL_RESOURCES = CROPS + ANIMALS + PRODUCTS

ALL_ACTIONS = FARMER_ACTIONS + MARKET_ACTIONS

PASSABLE_TILE_VALUES = (
    None,
    LOCKED,
)

EMPTY_TILE = None