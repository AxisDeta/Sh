import requests
import json

BASE_URL = "http://127.0.0.1:5000"

def test_arena():
    print("--- Starting Arena Logic Verification ---")
    
    # 1. Register a new user
    reg_data = {"username": "gladiator_test", "password": "password123"}
    resp = requests.post(f"{BASE_URL}/api/arena/register", json=reg_data)
    print(f"Registration: {resp.status_code} - {resp.json()}")

    # 2. Login
    login_resp = requests.post(f"{BASE_URL}/api/arena/login", json=reg_data)
    cookies = login_resp.cookies
    user_data = login_resp.json()['user']
    print(f"Login: {login_resp.status_code} - Balance: {user_data['wallet_balance']}")
    
    assert user_data['wallet_balance'] == 200.0, "Sign-in reward should be $200"

    # 3. Create a hero
    hero_data = {
        "name": "Verification Hero",
        "intelligence": 80, "strength": 70, "speed": 90,
        "durability": 60, "power": 75, "combat": 85,
        "image_url": "https://via.placeholder.com/250"
    }
    hero_resp = requests.post(f"{BASE_URL}/api/arena/create-hero", json=hero_data, cookies=cookies)
    hero = hero_resp.json()['hero']
    print(f"Hero Created: {hero['name']} (ID: {hero['id']})")

    # 4. Login as admin to create a boss
    admin_login = requests.post(f"{BASE_URL}/api/arena/login", json={"username": "admin", "password": "admin123"})
    admin_cookies = admin_login.cookies
    
    boss_data = {
        "name": "The Final Verification Boss",
        "intelligence": 95, "strength": 95, "speed": 95,
        "durability": 95, "power": 95, "combat": 95,
        "image_url": "https://via.placeholder.com/250"
    }
    boss_resp = requests.post(f"{BASE_URL}/api/admin/create-boss", json=boss_data, cookies=admin_cookies)
    print(f"Boss Created: {boss_resp.json()['success']}")

    # 5. Matchmake (Bet $15)
    match_resp = requests.post(f"{BASE_URL}/api/arena/matchmake", json={"hero_id": hero['id'], "bet": 15.0}, cookies=cookies)
    match_data = match_resp.json()
    print(f"Match Result: {match_data['success']}")
    print(f"Winner: {match_data['result']['winner_name']}")
    print(f"New Balance: {match_data['new_balance']}")

    # Verify wallet logic
    # If I bet 15 and win, I should have 200 + (15 * 0.5) = 207.5
    # If I bet 15 and lose, I should have 200 - (15 * 0.5) = 192.5
    expected_if_win = 200.0 + 7.5
    expected_if_loss = 200.0 - 7.5
    
    actual = match_data['new_balance']
    assert actual in [expected_if_win, expected_if_loss], f"Wallet balance incorrect: {actual}"
    
    print("--- Verification Successful! ---")

if __name__ == "__main__":
    try:
        test_arena()
    except Exception as e:
        print(f"Verification Failed: {e}")
