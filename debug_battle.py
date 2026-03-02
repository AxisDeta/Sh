from app import app, db
from models import Superhero
from battle_engine import simulate_battle, simulate_team_battle
import traceback

def test_engine():
    with app.app_context():
        print("--- Testing 1v1 Battle Engine ---")
        h1 = Superhero.query.get(1) # Typically Hulk or something
        h2 = Superhero.query.get(2) # Typically Superman or something
        
        if not h1 or not h2:
            print("Error: Could not find heroes with ID 1 and 2")
            return

        print(f"Testing {h1.name} vs {h2.name}")
        try:
            res = simulate_battle(h1, h2)
            print(f"Success! Winner: {res['winner']['name']}")
        except Exception as e:
            print(f"1v1 FAILED: {str(e)}")
            traceback.print_exc()

        print("\n--- Testing Team Battle Engine ---")
        try:
            team1 = [h1]
            team2 = [h2]
            res = simulate_team_battle(team1, team2)
            print(f"Success! Winner Team: {res['winner_team']}")
        except Exception as e:
            print(f"Team Battle FAILED: {str(e)}")
            traceback.print_exc()

if __name__ == "__main__":
    test_engine()
