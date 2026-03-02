import sqlite3

DB_PATH = "superheroes.db"

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Check for custom heroes (IDs starting with 1000x)
cursor.execute("SELECT id, name, image_url FROM superheroes WHERE id >= 10000 ORDER BY id")
custom_heroes = cursor.fetchall()

print(f"Total custom heroes: {len(custom_heroes)}\n")

if custom_heroes:
    print("Custom Heroes and their images:")
    for hero_id, name, img in custom_heroes:
        has_img = "✓" if img and not "CLASSIFIED" in img else "✗"
        print(f"{has_img} [{hero_id}] {name}: {img[:60]}..." if img else f"{has_img} [{hero_id}] {name}: NO IMAGE")
else:
    print("No custom heroes found in database.")
    print("\nTo add custom heroes, run: python custom_populate.py")

conn.close()
