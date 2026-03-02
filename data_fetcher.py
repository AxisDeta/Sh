import requests
import sqlite3
import json
import os

# API URL for all superhero data
API_URL = "https://akabab.github.io/superhero-api/api/all.json"
DB_PATH = "superheroes.db"

def augment_data(hero):
    """
    Augment hero data with weaknesses and situational strengths 
    based on their powerstats and biography.
    """
    stats = hero.get('powerstats', {})
    bio = hero.get('biography', {})
    name = hero.get('name', '').lower()

    # Default traits
    weaknesses = []
    situational_strengths = []

    # Simple logic-based augmentation
    if stats.get('durability', 0) > 90:
        situational_strengths.append("Extreme Physical Resistance")
    
    if stats.get('intelligence', 0) > 90:
        situational_strengths.append("Master Strategist")
        weaknesses.append("Over-analysis")

    if "kryptonite" in str(hero).lower() or name in ["superman"]:
        weaknesses.append("Kryptonite")
    
    if "magic" in str(hero).lower():
        weaknesses.append("Vulnerability to Magic")

    if stats.get('speed', 0) < 30:
        weaknesses.append("Low Mobility")

    # Add specific situational modifiers
    if "water" in str(hero).lower() or name in ["aquaman", "namor", "the deep"]:
        situational_strengths.append("Underwater Combat")
        weaknesses.append("Dehydration")

    # Viltrumite stats
    if "viltrumite" in str(hero).lower() or name in ["omni-man", "invincible", "thragg", "conquest"]:
        situational_strengths.append("Interplanetary Flight")
        weaknesses.append("Specific Sound Frequencies")

    hero['weaknesses'] = ", ".join(weaknesses) if weaknesses else "None Detected"
    hero['strengths'] = ", ".join(situational_strengths) if situational_strengths else "Standard"
    
    return hero

def setup_database():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS superheroes (
            id INTEGER PRIMARY KEY,
            name TEXT,
            slug TEXT,
            intelligence INTEGER,
            strength INTEGER,
            speed INTEGER,
            durability INTEGER,
            power INTEGER,
            combat INTEGER,
            publisher TEXT,
            alignment TEXT,
            gender TEXT,
            race TEXT,
            weaknesses TEXT,
            strengths TEXT,
            image_url TEXT
        )
    ''')
    conn.commit()
    return conn

def fetch_and_store():
    print("Fetching data from API...")
    response = requests.get(API_URL)
    if response.status_code != 200:
        print(f"Failed to fetch data: {response.status_code}")
        return

    heroes = response.json()
    conn = setup_database()
    cursor = conn.cursor()

    print(f"Processing and storing {len(heroes)} heroes from API...")
    for hero in heroes:
        hero = augment_data(hero)
        stats = hero.get('powerstats', {})
        bio = hero.get('biography', {})
        images = hero.get('images', {})
        
        cursor.execute('''
            INSERT OR REPLACE INTO superheroes 
            (id, name, slug, intelligence, strength, speed, durability, power, combat, publisher, alignment, gender, race, weaknesses, strengths, image_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            hero['id'],
            hero['name'],
            hero['slug'],
            stats.get('intelligence', 0),
            stats.get('strength', 0),
            stats.get('speed', 0),
            stats.get('durability', 0),
            stats.get('power', 0),
            stats.get('combat', 0),
            bio.get('publisher', 'Unknown'),
            bio.get('alignment', 'Unknown'),
            hero.get('appearance', {}).get('gender', 'Unknown'),
            hero.get('appearance', {}).get('race', 'Unknown'),
            hero['weaknesses'],
            hero['strengths'],
            images.get('md', '')
        ))

    # Custom Heroes Expansion - MASSIVE UPDATE
    print("Adding custom icons and ultimate debate characters...")
    custom_heroes = [
        # THE BOYS / GEN V
        {"id": 10001, "name": "Homelander", "powerstats": {"intelligence": 70, "strength": 95, "speed": 80, "durability": 95, "power": 100, "combat": 75}, "biography": {"publisher": "Vought", "alignment": "bad", "race": "Compound V"}, "images": {"md": "/static/img/custom/homelander.png"}},
        {"id": 10002, "name": "Queen Maeve", "powerstats": {"intelligence": 65, "strength": 85, "speed": 70, "durability": 85, "power": 80, "combat": 85}, "biography": {"publisher": "Vought", "alignment": "good"}, "images": {"md": "https://static.wikia.nocookie.net/amazons-the-boys/images/b/b3/Queen_Maeve_S3_Poster.jpg"}},
        {"id": 10003, "name": "Soldier Boy", "powerstats": {"intelligence": 60, "strength": 90, "speed": 75, "durability": 90, "power": 90, "combat": 85}, "biography": {"publisher": "Vought", "alignment": "bad"}, "images": {"md": "https://static.wikia.nocookie.net/amazons-the-boys/images/d/df/Soldier_Boy_S3.jpg"}},
        {"id": 10004, "name": "A-Train", "powerstats": {"intelligence": 55, "strength": 60, "speed": 95, "durability": 60, "power": 75, "combat": 70}, "biography": {"publisher": "Vought", "alignment": "neutral"}, "images": {"md": "https://static.wikia.nocookie.net/amazons-the-boys/images/d/df/A-Train_S3.jpg"}},
        {"id": 10005, "name": "Marie Moreau", "powerstats": {"intelligence": 75, "strength": 40, "speed": 35, "durability": 45, "power": 95, "combat": 60}, "biography": {"publisher": "Vought / Gen V", "alignment": "good"}, "images": {"md": "https://static.wikia.nocookie.net/amazons-the-boys/images/4/4c/Marie_Moreau.jpg"}},
        
        # INVINCIBLE
        {"id": 10010, "name": "Omni-Man", "powerstats": {"intelligence": 80, "strength": 95, "speed": 95, "durability": 95, "power": 90, "combat": 95}, "biography": {"publisher": "Image", "alignment": "neutral", "race": "Viltrumite"}, "images": {"md": "/static/img/custom/omni-man.png"}},
        {"id": 10011, "name": "Invincible", "powerstats": {"intelligence": 70, "strength": 90, "speed": 90, "durability": 90, "power": 85, "combat": 85}, "biography": {"publisher": "Image", "alignment": "good", "race": "Viltrumite"}, "images": {"md": "/static/img/custom/invincible.png"}},
        {"id": 10012, "name": "Thragg", "powerstats": {"intelligence": 90, "strength": 100, "speed": 100, "durability": 100, "power": 100, "combat": 100}, "biography": {"publisher": "Image", "alignment": "bad", "race": "Viltrumite"}, "images": {"md": "https://static.wikia.nocookie.net/invincible/images/4/4b/Thragg_Comic.jpg"}},
        {"id": 10013, "name": "Battle Beast", "powerstats": {"intelligence": 90, "strength": 98, "speed": 85, "durability": 98, "power": 80, "combat": 100}, "biography": {"publisher": "Image", "alignment": "neutral"}, "images": {"md": "https://static.wikia.nocookie.net/invincible/images/2/22/Battle_Beast.png"}},
        {"id": 10014, "name": "Atom Eve", "powerstats": {"intelligence": 95, "strength": 80, "speed": 75, "durability": 95, "power": 100, "combat": 70}, "biography": {"publisher": "Image", "alignment": "good"}, "images": {"md": "https://static.wikia.nocookie.net/invincible/images/c/c5/Atom_Eve.png"}},

        # WATCHMEN
        {"id": 10020, "name": "Dr. Manhattan", "powerstats": {"intelligence": 100, "strength": 100, "speed": 100, "durability": 100, "power": 100, "combat": 100}, "biography": {"publisher": "DC / Watchmen", "alignment": "neutral"}, "images": {"md": "/static/img/custom/dr-manhattan.png"}},
        {"id": 10021, "name": "Ozymandias", "powerstats": {"intelligence": 100, "strength": 35, "speed": 40, "durability": 30, "power": 20, "combat": 95}, "biography": {"publisher": "DC / Watchmen", "alignment": "bad"}, "images": {"md": "https://static.wikia.nocookie.net/watchmen/images/1/1a/Ozymandias.jpg"}},

        # ANIME / MANGA DEBATES
        {"id": 10050, "name": "Saitama", "powerstats": {"intelligence": 50, "strength": 100, "speed": 100, "durability": 100, "power": 100, "combat": 60}, "biography": {"publisher": "One Punch Man", "alignment": "good"}, "images": {"md": "/static/img/custom/saitama.png"}},
        {"id": 10051, "name": "Goku", "powerstats": {"intelligence": 60, "strength": 100, "speed": 100, "durability": 98, "power": 100, "combat": 100}, "biography": {"publisher": "Dragon Ball", "alignment": "good", "race": "Saiyan"}, "images": {"md": "/static/img/custom/goku.png"}},
        {"id": 10052, "name": "All Might", "powerstats": {"intelligence": 80, "strength": 95, "speed": 90, "durability": 90, "power": 95, "combat": 95}, "biography": {"publisher": "My Hero Academia", "alignment": "good"}, "images": {"md": "https://static.wikia.nocookie.net/bokunoheroacademia/images/5/55/All_Might_Hero_Form.png"}},

        # UMBRELLA ACADEMY
        {"id": 10030, "name": "Number Five", "powerstats": {"intelligence": 95, "strength": 40, "speed": 100, "durability": 45, "power": 95, "combat": 95}, "biography": {"publisher": "Dark Horse", "alignment": "good"}, "images": {"md": "https://static.wikia.nocookie.net/umbrellaacademy/images/6/6f/Number_Five_S3.jpg"}},
        
        # OTHERS
        {"id": 10040, "name": "Spawn", "powerstats": {"intelligence": 75, "strength": 98, "speed": 90, "durability": 100, "power": 100, "combat": 95}, "biography": {"publisher": "Image", "alignment": "neutral"}, "images": {"md": "https://static.wikia.nocookie.net/spawn/images/d/d4/Spawn.png"}},
        {"id": 10041, "name": "Hellboy", "powerstats": {"intelligence": 80, "strength": 85, "speed": 60, "durability": 95, "power": 80, "combat": 90}, "biography": {"publisher": "Dark Horse", "alignment": "good"}, "images": {"md": "https://static.wikia.nocookie.net/hellboy/images/8/8e/Hellboy.jpg"}},
        {"id": 10042, "name": "The Tick", "powerstats": {"intelligence": 25, "strength": 100, "speed": 60, "durability": 100, "power": 90, "combat": 50}, "biography": {"publisher": "New England Comics", "alignment": "good"}, "images": {"md": "https://static.wikia.nocookie.net/thetick/images/d/d4/TheTick.jpg"}}
    ]

    for hero in custom_heroes:
        hero['slug'] = str(hero['id']) + "-" + hero['name'].lower().replace(" ", "-")
        hero = augment_data(hero)
        stats = hero.get('powerstats', {})
        bio = hero.get('biography', {})
        images = hero.get('images', {})
        cursor.execute('''
            INSERT OR REPLACE INTO superheroes 
            (id, name, slug, intelligence, strength, speed, durability, power, combat, publisher, alignment, gender, race, weaknesses, strengths, image_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            hero['id'],
            hero['name'],
            hero['slug'],
            stats.get('intelligence', 0),
            stats.get('strength', 0),
            stats.get('speed', 0),
            stats.get('durability', 0),
            stats.get('power', 0),
            stats.get('combat', 0),
            bio.get('publisher', 'Unknown'),
            bio.get('alignment', 'Unknown'),
            hero.get('appearance', {}).get('gender', 'Unknown'),
            hero.get('appearance', {}).get('race', 'Unknown'),
            hero['weaknesses'],
            hero['strengths'],
            images.get('md', '')
        ))

    conn.commit()
    conn.close()
    print("Database updated with expanded roster.")

if __name__ == "__main__":
    fetch_and_store()
