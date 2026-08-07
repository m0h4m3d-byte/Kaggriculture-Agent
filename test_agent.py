"""
test_agent.py

Test the Kaggriculture Agent against built-in opponents.
"""

from kaggle_environments import make
from main import agent_function


def test_against_random(games: int = 5, turns: int = 720):
    """Test the agent against the random baseline."""
    print(f"\n{'='*60}")
    print(f"Testing against RANDOM opponent ({games} games)")
    print(f"{'='*60}")
    
    wins = 0
    losses = 0
    ties = 0
    
    for i in range(games):
        env = make("kaggriculture", configuration={"episodeSteps": turns}, debug=False)
        env.run([agent_function, "random"])
        final = env.steps[-1]
        
        our_score = final[0].reward
        opponent_score = final[1].reward
        
        if our_score > opponent_score:
            wins += 1
            result = "WIN"
        elif our_score < opponent_score:
            losses += 1
            result = "LOSS"
        else:
            ties += 1
            result = "TIE"
        
        print(f"Game {i+1}: {result} | Our: ${our_score:,.0f} | Random: ${opponent_score:,.0f}")
    
    print(f"\n📊 Results vs RANDOM:")
    print(f"  Wins:  {wins}/{games} ({wins/games*100:.1f}%)")
    print(f"  Losses: {losses}/{games} ({losses/games*100:.1f}%)")
    print(f"  Ties:   {ties}/{games} ({ties/games*100:.1f}%)")
    
    return wins, losses, ties


def test_against_starter(games: int = 5, turns: int = 720):
    """Test the agent against the starter baseline."""
    print(f"\n{'='*60}")
    print(f"Testing against STARTER opponent ({games} games)")
    print(f"{'='*60}")
    
    wins = 0
    losses = 0
    ties = 0
    
    for i in range(games):
        env = make("kaggriculture", configuration={"episodeSteps": turns}, debug=False)
        env.run([agent_function, "starter"])
        final = env.steps[-1]
        
        our_score = final[0].reward
        opponent_score = final[1].reward
        
        if our_score > opponent_score:
            wins += 1
            result = "WIN"
        elif our_score < opponent_score:
            losses += 1
            result = "LOSS"
        else:
            ties += 1
            result = "TIE"
        
        print(f"Game {i+1}: {result} | Our: ${our_score:,.0f} | Starter: ${opponent_score:,.0f}")
    
    print(f"\n📊 Results vs STARTER:")
    print(f"  Wins:  {wins}/{games} ({wins/games*100:.1f}%)")
    print(f"  Losses: {losses}/{games} ({losses/games*100:.1f}%)")
    print(f"  Ties:   {ties}/{games} ({ties/games*100:.1f}%)")
    
    return wins, losses, ties


def test_against_self(games: int = 3, turns: int = 720):
    """Test the agent against itself."""
    print(f"\n{'='*60}")
    print(f"Testing agent against itself ({games} games)")
    print(f"{'='*60}")
    
    for i in range(games):
        env = make("kaggriculture", configuration={"episodeSteps": turns}, debug=False)
        env.run([agent_function, agent_function])
        final = env.steps[-1]
        
        # Handle None values
        p0_score = final[0].reward if final[0].reward is not None else 0
        p1_score = final[1].reward if final[1].reward is not None else 0
        
        if p0_score > p1_score:
            result = "Player 0 wins"
        elif p0_score < p1_score:
            result = "Player 1 wins"
        else:
            result = "TIE"
        
        print(f"Game {i+1}: {result} | P0: ${p0_score:,.0f} | P1: ${p1_score:,.0f}")


def quick_render(turns: int = 100):
    """Render a quick game for visualization."""
    print(f"\n{'='*60}")
    print(f"Rendering a quick game ({turns} turns)")
    print(f"{'='*60}")
    
    env = make("kaggriculture", configuration={"episodeSteps": turns}, debug=True)
    env.run([agent_function, "random"])
    
    final = env.steps[-1]
    print(f"\nFinal Scores:")
    print(f"  Our Agent: ${final[0].reward:,.0f}")
    print(f"  Random:    ${final[1].reward:,.0f}")
    
    if final[0].reward > final[1].reward:
        print("  🏆 Our Agent WINS!")
    elif final[0].reward < final[1].reward:
        print("  😢 Our Agent Loses")
    else:
        print("  🤝 TIE")
    
    # Render if in notebook or save replay
    try:
        env.render(mode="ipython", width=800, height=800)
        print("\n✅ Render successful (notebook mode)")
    except:
        print("\n⚠️ Cannot render (not in notebook). Saving replay instead...")
        import json
        with open("test_replay.json", "w") as f:
            json.dump(env.toJSON(), f)
        print("✅ Replay saved to test_replay.json")


def main():
    """Run all tests."""
    print("\n" + "="*60)
    print("🧪 KAGGRICULTURE AGENT TEST SUITE")
    print("="*60)
    
    # Test against Random
    test_against_random(games=5)
    
    # Test against Starter
    test_against_starter(games=5)
    
    # Test against itself
    test_against_self(games=3)
    
    # Quick render
    quick_render(turns=200)
    
    print("\n" + "="*60)
    print("✅ All tests complete!")
    print("="*60)


if __name__ == "__main__":
    main()