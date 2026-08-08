"""
test_imports.py

Quick import test to verify all modules are working correctly.
Run this file to check if everything is set up properly.
"""

try:
    from constants import *
    from gamestate import GameState
    from crop_lifecycle import CROP_CONFIGS, get_crop_config
    from actions import ActionBuilder
    from pathfinding import find_path_bfs, next_move_direction
    from task import Task, TaskBuilder, TaskPriority
    from main import KaggricultureAgent
    
    print("✅ All imports successful!")
    print(f"✅ CROP_CONFIGS loaded: {len(CROP_CONFIGS)} crops")
    print(f"✅ Agent ready: {KaggricultureAgent}")
    print("\n📋 Available crops:")
    for crop_name, config in CROP_CONFIGS.items():
        print(f"  - {crop_name}: Seed=${config.seed_cost}, Base Price=${config.base_price}")
    
    print("\n🎉 Everything is working correctly!")
    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()