from app import app, db, Superhero

with app.app_context():
    total = Superhero.query.count()
    official = Superhero.query.filter(Superhero.publisher != 'Custom').count()
    custom = Superhero.query.filter(Superhero.publisher == 'Custom').count()
    
    print(f"Total heroes: {total}")
    print(f"Official heroes (publisher != 'Custom'): {official}")
    print(f"Custom heroes: {custom}")
    
    if total > 0:
        print("\nFirst 5 heroes:")
        for hero in Superhero.query.limit(5).all():
            print(f"  - {hero.name} (publisher: {hero.publisher})")
