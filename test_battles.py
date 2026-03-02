import requests
import json

BASE_URL = "http://localhost:5000"

print("=" * 60)
print("Testing 1v1 Battle Engine")
print("=" * 60)

# Get some heroes first
print("\n[1] Fetching available heroes...")
res = requests.get(f"{BASE_URL}/api/all-heroes")
heroes = res.json()

if len(heroes) < 2:
    print("Error: Not enough heroes in database")
    exit(1)

hero1 = heroes[0]
hero2 = heroes[1]

print(f"Hero 1: {hero1['name']} (ID: {hero1['id']})")
print(f"Hero 2: {hero2['name']} (ID: {hero2['id']})")

# Test 1v1 battle
print("\n[2] Testing 1v1 Battle...")
battle_data = {
    "hero1": hero1['id'],
    "hero2": hero2['id'],
    "situation": "Neutral",
    "prep_time": False
}

try:
    res = requests.post(f"{BASE_URL}/api/battle", json=battle_data)
    print(f"Status: {res.status_code}")
    
    if res.status_code == 200:
        result = res.json()
        print(f"Winner: {result['winner']['name']}")
        print(f"Score: {result['score1']} vs {result['score2']}")
        print("✓ 1v1 Battle: SUCCESS")
    else:
        print(f"Error: {res.json()}")
        print("✗ 1v1 Battle: FAILED")
except Exception as e:
    print(f"Exception: {str(e)}")
    print("✗ 1v1 Battle: FAILED")

# Test Team Battle
print("\n[3] Testing Team Battle...")
team_data = {
    "team1": [heroes[0]['id'], heroes[1]['id']],
    "team2": [heroes[2]['id'], heroes[3]['id']],
    "situation": "Neutral"
}

try:
    res = requests.post(f"{BASE_URL}/api/team-battle", json=team_data)
    print(f"Status: {res.status_code}")
    
    if res.status_code == 200:
        result = res.json()
        print(f"Winner Team: {result['winner_team']}")
        print(f"Score: {result['score1']} vs {result['score2']}")
        print("✓ Team Battle: SUCCESS")
    else:
        print(f"Error: {res.json()}")
        print("✗ Team Battle: FAILED")
except Exception as e:
    print(f"Exception: {str(e)}")
    print("✗ Team Battle: FAILED")

print("\n" + "=" * 60)
