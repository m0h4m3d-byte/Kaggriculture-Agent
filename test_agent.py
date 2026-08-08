"""
test_agent.py - Updated with detailed logging
"""

from kaggle_environments import make
from main import agent_function
import json


def test_against_random_with_details(games: int = 3, turns: int = 720):
    """Test with detailed logging."""
    print(f"\n{'='*60}")
    print(f"Testing against RANDOM with details ({games} games)")
    print(f"{'='*60}")
    
    for i in range(games):
        print(f"\n--- Game {i+1} ---")
        
        # Enable debug mode for detailed logs
        env = make("kaggriculture", configuration={"episodeSteps": turns}, debug=True)
        env.run([agent_function, "random"])
        
        final = env.steps[-1]
        
        # Get agent actions from history
        actions_taken = []
        for step in env.steps:
            if step and len(step) > 0:
                # Get first agent's action
                action = step[0].action if hasattr(step[0], 'action') else None
                if action:
                    actions_taken.append(action)
        
        print(f"  Actions taken: {len(actions_taken)}")
        print(f"  First 5 actions: {actions_taken[:5]}")
        print(f"  Last 5 actions: {actions_taken[-5:]}")
        
        # Count action types
        action_counts = {}
        for action in actions_taken:
            if isinstance(action, dict):
                farmer_action = action.get("farmer", ["UNKNOWN"])[0]
                action_counts[farmer_action] = action_counts.get(farmer_action, 0) + 1
        
        print(f"  Action counts: {action_counts}")
        
        our_score = final[0].reward if final[0].reward is not None else 0
        opponent_score = final[1].reward if final[1].reward is not None else 0
        
        print(f"  Our: ${our_score:,.0f} | Random: ${opponent_score:,.0f}")
        print(f"  Result: {'WIN 🏆' if our_score > opponent_score else 'LOSS 😢' if our_score < opponent_score else 'TIE 🤝'}")
        
        # Save replay for detailed analysis
        with open(f"replay_game_{i+1}.json", "w") as f:
            json.dump(env.toJSON(), f)
        print(f"  Replay saved to replay_game_{i+1}.json")


def test_with_verbose_logging():
    """Test with verbose logging to see agent decisions."""
    print(f"\n{'='*60}")
    print("Testing with VERBOSE logging")
    print(f"{'='*60}")
    
    # Enable debug mode and verbose logging
    env = make("kaggriculture", configuration={"episodeSteps": 720}, debug=True)
    
    # Run with logging
    env.run([agent_function, "random"])
    
    # Show step-by-step for first 10 steps
    print("\nFirst 10 steps:")
    for i, step in enumerate(env.steps[:10]):
        if step and len(step) > 0:
            action = step[0].action if hasattr(step[0], 'action') else None
            obs = step[0].observation if hasattr(step[0], 'observation') else None
            
            if obs:
                day = obs.get("day", 0)
                hour = obs.get("hour", 0)
                money = obs.get("farms", [{}, {}])[0].get("money", 0)
                print(f"  Step {i}: Day {day}, Hour {hour}, Money ${money:,.0f}")
            
            if action:
                print(f"    Action: {action}")
    
    # Final result
    final = env.steps[-1]
    our_score = final[0].reward if final[0].reward is not None else 0
    opponent_score = final[1].reward if final[1].reward is not None else 0
    
    print(f"\nFinal: Our ${our_score:,.0f} vs Random ${opponent_score:,.0f}")
    print(f"Result: {'WIN 🏆' if our_score > opponent_score else 'LOSS 😢' if our_score < opponent_score else 'TIE 🤝'}")


def analyze_agent_behavior():
    """Analyze what the agent actually does."""
    print(f"\n{'='*60}")
    print("Analyzing Agent Behavior")
    print(f"{'='*60}")
    
    env = make("kaggriculture", configuration={"episodeSteps": 720}, debug=True)
    env.run([agent_function, "random"])
    
    # Count all actions
    action_counts = {}
    move_counts = {}
    market_actions = []
    
    for step in env.steps:
        if step and len(step) > 0:
            action = step[0].action if hasattr(step[0], 'action') else None
            if action and isinstance(action, dict):
                # Farmer action
                farmer_action = action.get("farmer", ["UNKNOWN"])[0]
                action_counts[farmer_action] = action_counts.get(farmer_action, 0) + 1
                
                # Movement tracking
                if farmer_action in ["NORTH", "SOUTH", "EAST", "WEST"]:
                    move_counts[farmer_action] = move_counts.get(farmer_action, 0) + 1
                
                # Market actions
                market = action.get("market", [])
                for order in market:
                    if order:
                        market_actions.append(order[0] if len(order) > 0 else "UNKNOWN")
    
    print("\n📊 Action Analysis:")
    print(f"  Total actions: {sum(action_counts.values())}")
    print(f"  Action breakdown:")
    for action, count in sorted(action_counts.items(), key=lambda x: x[1], reverse=True):
        print(f"    {action}: {count}")
    
    print(f"\n🚶 Movement breakdown:")
    for direction, count in sorted(move_counts.items(), key=lambda x: x[1], reverse=True):
        print(f"    {direction}: {count}")
    
    print(f"\n💰 Market actions:")
    if market_actions:
        market_counts = {}
        for action in market_actions:
            market_counts[action] = market_counts.get(action, 0) + 1
        for action, count in sorted(market_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"    {action}: {count}")
    else:
        print("    No market actions taken!")


def full_test_with_details():
    """Complete test with detailed analysis."""
    print("\n" + "="*60)
    print("🧪 KAGGRICULTURE FULL TEST WITH DETAILS")
    print("="*60)
    
    # 1. Regular tests
    test_against_random_with_details(games=3, turns=720)
    
    # 2. Verbose logging
    test_with_verbose_logging()
    
    # 3. Behavior analysis
    analyze_agent_behavior()
    
    print("\n" + "="*60)
    print("✅ All tests complete with details!")
    print("="*60)


if __name__ == "__main__":
    full_test_with_details()