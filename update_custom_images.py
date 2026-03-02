import sqlite3

DB_PATH = "superheroes.db"

# Map hero names to their image filenames
HERO_IMAGES = {
    "Dr. Manhattan": "/static/img/custom/dr-manhattan.png",
    "Saitama": "/static/img/custom/saitama.png",
    "Goku": "/static/img/custom/goku.png",
    "Homelander": "/static/img/custom/homelander.png",
    "Omni-Man": "/static/img/custom/omni-man.png",
    "Invincible": "/static/img/custom/invincible.png",
}

def update_custom_images():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    print("Updating hero images from /static/img/custom folder...\n")
    
    for name, image_path in HERO_IMAGES.items():
        cursor.execute("UPDATE superheroes SET image_url = ? WHERE name = ?", (image_path, name))
        rows_updated = cursor.rowcount
        if rows_updated > 0:
            print(f"✓ {name} -> {image_path}")
        else:
            print(f"✗ {name} not found in database")
    
    conn.commit()
    
    # Verify the updates
    print("\n--- Verification ---")
    cursor.execute("SELECT name, image_url FROM superheroes WHERE id >= 10000 AND image_url LIKE '%/static/img/custom%' ORDER BY id")
    updated = cursor.fetchall()
    print(f"\nHeroes now using local images: {len(updated)}")
    for name, img_path in updated:
        print(f"  ✓ {name}: {img_path}")
    
    conn.close()
    print("\n✅ Image update complete!")

if __name__ == "__main__":
    update_custom_images()
