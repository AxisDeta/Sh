import sqlite3
from urllib.parse import quote

DB_PATH = "superheroes.db"

# Mapping of hero names to better image placeholders/URLs
HERO_IMAGES = {
    "Homelander": "/static/img/custom/homelander.png",
    "Omni-Man": "/static/img/custom/omni-man.png",
    "Invincible": "/static/img/custom/invincible.png",
    "Saitama": "/static/img/custom/saitama.png",
    "Goku": "/static/img/custom/goku.png",
    "Dr. Manhattan": "/static/img/custom/dr-manhattan.png",
    "Queen Maeve": "/static/img/custom/queen-maeve.png", # Added if exists, otherwise placeholder will be used
    "Soldier Boy": "/static/img/custom/soldier-boy.png",
    "Marie Moreau": "https://via.placeholder.com/250x350/cc0000/ffffff?text=Marie+Moreau",
    "Black Noir": "https://via.placeholder.com/250x350/000000/ffffff?text=Black+Noir",
    "Starlight": "https://via.placeholder.com/250x350/ffeb3b/000000?text=Starlight",
    "The Deep": "https://via.placeholder.com/250x350/1e90ff/ffffff?text=The+Deep",
    "Stormfront": "https://via.placeholder.com/250x350/ffd700/000000?text=Stormfront",
    "Thragg": "https://via.placeholder.com/250x350/8b0000/ffffff?text=Thragg",
    "Battle Beast": "https://via.placeholder.com/250x350/ff6347/ffffff?text=Battle+Beast",
    "Atom Eve": "https://via.placeholder.com/250x350/00ff00/000000?text=Atom+Eve",
    "Allen the Alien": "https://via.placeholder.com/250x350/4b0082/ffffff?text=Allen",
    "Conquest": "https://via.placeholder.com/250x350/722f37/ffff00?text=Conquest",
    "Ozymandias": "https://via.placeholder.com/250x350/daa520/000000?text=Ozymandias",
    "Rorschach": "https://via.placeholder.com/250x350/ffffff/000000?text=Rorschach",
    "Nite Owl": "https://via.placeholder.com/250x350/2f4f4f/ffb347?text=Nite+Owl",
    "All Might": "https://via.placeholder.com/250x350/ff6f00/ffffff?text=All+Might",
    "Spawn": "https://via.placeholder.com/250x350/228b22/ff0000?text=Spawn",
    "Hellboy": "https://via.placeholder.com/250x350/8b4513/ffff00?text=Hellboy",
    "The Tick": "https://via.placeholder.com/250x350/0000ff/ffff00?text=The+Tick",
    "Judge Dredd": "https://via.placeholder.com/250x350/ff0000/ffff00?text=Judge+Dredd",
    "Number Five": "https://via.placeholder.com/250x350/000000/00ff00?text=No.+Five",
    "Viktor Hargreeves": "https://via.placeholder.com/250x350/2f1b3c/ff1493?text=Viktor",
}

def fix_missing_images():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 1. Force update for heroes in HERO_IMAGES mapping
    print("Applying custom image overrides...")
    for name, new_url in HERO_IMAGES.items():
        cursor.execute("UPDATE superheroes SET image_url = ? WHERE name = ?", (new_url, name))
        if cursor.rowcount > 0:
            print(f"Applied custom image for: {name}")

    # 2. Find all heroes with CLASSIFIED placeholder
    cursor.execute("SELECT id, name FROM superheroes WHERE image_url LIKE '%CLASSIFIED%'")
    heroes = cursor.fetchall()
    
    print(f"\nFound {len(heroes)} heroes with CLASSIFIED placeholders")
    for hero_id, name in heroes:
        new_url = HERO_IMAGES.get(name, f"https://via.placeholder.com/250x350/1a0a2e/00ff9f?text={quote(name)}")
        cursor.execute("UPDATE superheroes SET image_url = ? WHERE id = ?", (new_url, hero_id))
        print(f"Fixed: {name}")
    
    # 3. Fix any NULL or empty image_url fields
    cursor.execute("SELECT id, name FROM superheroes WHERE image_url IS NULL OR image_url = ''")
    empty_heroes = cursor.fetchall()
    
    print(f"\nFound {len(empty_heroes)} heroes with empty image URLs")
    for hero_id, name in empty_heroes:
        new_url = HERO_IMAGES.get(name, f"https://via.placeholder.com/250x350/1a0a2e/00ff9f?text={quote(name)}")
        cursor.execute("UPDATE superheroes SET image_url = ? WHERE id = ?", (new_url, hero_id))
        print(f"Fixed empty image: {name}")
    
    conn.commit()
    conn.close()
    print("\n[Done] Database image paths synchronized.")

if __name__ == "__main__":
    try:
        fix_missing_images()
    except Exception as e:
        print(f"Error during image fix: {str(e)}")
