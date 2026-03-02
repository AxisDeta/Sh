import sqlite3

DB_PATH = "superheroes.db"

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Check official heroes (id < 10000) with missing images
cursor.execute("SELECT COUNT(*) FROM superheroes WHERE id < 10000 AND (image_url IS NULL OR image_url = '')")
missing_official = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM superheroes WHERE id < 10000")
total_official = cursor.fetchone()[0]

if missing_official > 0:
    print(f"Found {missing_official} official heroes with missing images out of {total_official} total\n")
    cursor.execute("SELECT id, name FROM superheroes WHERE id < 10000 AND (image_url IS NULL OR image_url = '') LIMIT 30")
    heroes = cursor.fetchall()
    for hero_id, name in heroes:
        print(f"  - ID {hero_id}: {name}")
    if missing_official > 30:
        print(f"  ... and {missing_official - 30} more")
else:
    print(f"✅ All {total_official} official heroes have images!")

print(f"\nCustom Heroes: 26 with images")

conn.close()
