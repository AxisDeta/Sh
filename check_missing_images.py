import sqlite3

DB_PATH = "superheroes.db"

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Check custom heroes with image issues
cursor.execute("SELECT COUNT(*) FROM superheroes WHERE id >= 10000")
total_custom = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM superheroes WHERE id >= 10000 AND (image_url IS NULL OR image_url = '')")
missing = cursor.fetchone()[0]

cursor.execute("SELECT id, name FROM superheroes WHERE id >= 10000 AND (image_url IS NULL OR image_url = '')")
missing_heroes = cursor.fetchall()

print(f"Custom Heroes: {total_custom} total")
print(f"Missing images: {missing}")

if missing_heroes:
    print("\nHeroes missing images:")
    for hero_id, name in missing_heroes:
        print(f"  - ID {hero_id}: {name}")
else:
    print("\n✅ All custom heroes have images!")

conn.close()
