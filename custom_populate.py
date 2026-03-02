import requests
import sqlite3
import json
import os

DB_PATH = "superheroes.db"

def augment_data(hero):
    stats = hero.get('powerstats', {})
    name = hero.get('name', '').lower()
    weaknesses = []
    situational_strengths = []

    if stats.get('durability', 0) > 90:
        situational_strengths.append("Extreme Physical Resistance")
    if stats.get('intelligence', 0) > 90:
        situational_strengths.append("Master Strategist")
    if "kryptonite" in str(hero).lower() or name == "superman":
        weaknesses.append("Kryptonite")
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

def populate_custom():
    conn = setup_database()
    cursor = conn.cursor()

    # Base "Classified" placeholder matches our theme: Black, Yellow, Bold
    CLASSIFIED_IMG = "https://via.placeholder.com/250x350/111/ffde00?text=CLASSIFIED+DATA"

    custom_heroes = [
        # THE BOYS (ID: 10001-10009)
        {"id": 10001, "name": "Homelander", "stats": [70, 95, 80, 95, 100, 75], "pub": "Vought", "img": "/static/img/custom/homelander.png"},
        {"id": 10002, "name": "Queen Maeve", "stats": [65, 85, 70, 85, 80, 85], "pub": "Vought", "img": CLASSIFIED_IMG},
        {"id": 10003, "name": "Soldier Boy", "stats": [60, 90, 75, 90, 90, 85], "pub": "Vought", "img": CLASSIFIED_IMG},
        {"id": 10004, "name": "A-Train", "stats": [55, 60, 95, 60, 75, 70], "pub": "Vought", "img": CLASSIFIED_IMG},
        {"id": 10005, "name": "Marie Moreau", "stats": [75, 40, 35, 45, 95, 60], "pub": "Vought / Gen V", "img": CLASSIFIED_IMG},
        {"id": 10006, "name": "Black Noir", "stats": [75, 80, 70, 85, 10, 95], "pub": "Vought", "img": CLASSIFIED_IMG},
        {"id": 10007, "name": "Starlight", "stats": [70, 65, 60, 70, 85, 65], "pub": "Vought", "img": CLASSIFIED_IMG},
        {"id": 10008, "name": "The Deep", "stats": [40, 70, 60, 75, 60, 50], "pub": "Vought", "img": CLASSIFIED_IMG},
        {"id": 10009, "name": "Stormfront", "stats": [75, 85, 85, 85, 95, 80], "pub": "Vought", "img": CLASSIFIED_IMG},

        # INVINCIBLE (ID: 10010-10019)
        {"id": 10010, "name": "Omni-Man", "stats": [80, 95, 95, 95, 90, 95], "pub": "Image", "img": "/static/img/custom/omni-man.png"},
        {"id": 10011, "name": "Invincible", "stats": [70, 90, 90, 90, 85, 85], "pub": "Image", "img": "/static/img/custom/invincible.png"},
        {"id": 10012, "name": "Thragg", "stats": [90, 100, 100, 100, 100, 100], "pub": "Image", "img": CLASSIFIED_IMG},
        {"id": 10013, "name": "Battle Beast", "stats": [90, 98, 85, 98, 80, 100], "pub": "Image", "img": CLASSIFIED_IMG},
        {"id": 10014, "name": "Atom Eve", "stats": [95, 80, 75, 95, 100, 70], "pub": "Image", "img": CLASSIFIED_IMG},
        {"id": 10015, "name": "Allen the Alien", "stats": [80, 98, 95, 98, 95, 90], "pub": "Image", "img": CLASSIFIED_IMG},
        {"id": 10016, "name": "Conquest", "stats": [80, 97, 95, 98, 90, 100], "pub": "Image", "img": CLASSIFIED_IMG},

        # WATCHMEN (ID: 10020-10029)
        {"id": 10020, "name": "Dr. Manhattan", "stats": [100, 100, 100, 100, 100, 100], "pub": "DC / Watchmen", "img": "/static/img/custom/dr-manhattan.png"},
        {"id": 10021, "name": "Ozymandias", "stats": [100, 35, 40, 30, 20, 95], "pub": "DC / Watchmen", "img": CLASSIFIED_IMG},
        {"id": 10022, "name": "Rorschach", "stats": [75, 30, 30, 30, 10, 85], "pub": "DC / Watchmen", "img": CLASSIFIED_IMG},
        {"id": 10023, "name": "Nite Owl", "stats": [85, 30, 35, 30, 0, 75], "pub": "DC / Watchmen", "img": CLASSIFIED_IMG},

        # ANIME / MANGA (ID: 10050+)
        {"id": 10050, "name": "Saitama", "stats": [50, 100, 100, 100, 100, 60], "pub": "One Punch Man", "img": "/static/img/custom/saitama.png"},
        {"id": 10051, "name": "Goku", "stats": [60, 100, 100, 98, 100, 100], "pub": "Dragon Ball", "img": "/static/img/custom/goku.png"},
        {"id": 10052, "name": "All Might", "stats": [80, 95, 90, 90, 95, 95], "pub": "My Hero Academia", "img": CLASSIFIED_IMG},

        # MISC (ID: 10040-10049)
        {"id": 10040, "name": "Spawn", "stats": [75, 98, 90, 100, 100, 95], "pub": "Image", "img": CLASSIFIED_IMG},
        {"id": 10041, "name": "Hellboy", "stats": [80, 85, 60, 95, 80, 90], "pub": "Dark Horse", "img": CLASSIFIED_IMG},
        {"id": 10042, "name": "The Tick", "stats": [25, 100, 60, 100, 90, 50], "pub": "New England Comics", "img": CLASSIFIED_IMG},
        {"id": 10043, "name": "Judge Dredd", "stats": [85, 30, 30, 40, 10, 95], "pub": "Rebellion", "img": CLASSIFIED_IMG},
        {"id": 10044, "name": "Number Five", "stats": [95, 40, 100, 45, 95, 95], "pub": "Dark Horse", "img": CLASSIFIED_IMG},
        {"id": 10045, "name": "Viktor Hargreeves", "stats": [70, 90, 40, 60, 100, 80], "pub": "Dark Horse", "img": CLASSIFIED_IMG}
    ]

    for hero in custom_heroes:
        slug = str(hero['id']) + "-" + hero['name'].lower().replace(" ", "-")
        h_data = {
            'name': hero['name'],
            'powerstats': {
                'intelligence': hero['stats'][0],
                'strength': hero['stats'][1],
                'speed': hero['stats'][2],
                'durability': hero['stats'][3],
                'power': hero['stats'][4],
                'combat': hero['stats'][5]
            }
        }
        h_data = augment_data(h_data)
        
        cursor.execute('''
            INSERT OR REPLACE INTO superheroes 
            (id, name, slug, intelligence, strength, speed, durability, power, combat, publisher, alignment, image_url, weaknesses, strengths)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            hero['id'], hero['name'], slug,
            hero['stats'][0], hero['stats'][1], hero['stats'][2], 
            hero['stats'][3], hero['stats'][4], hero['stats'][5],
            hero['pub'], "neutral", hero['img'],
            h_data['weaknesses'], h_data['strengths']
        ))

    conn.commit()
    conn.close()
    print("Database updated with 30+ custom heroes and images.")

if __name__ == "__main__":
    populate_custom()
