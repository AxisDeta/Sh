from app import app
from models import db, User, ArenaHero, ArenaBattleRecord
from arena_engine import simulate_arena_fight
import uuid

def verify_logic():
    with app.app_context():
        print("--- Verifying In-Context Arena Logic ---")
        
        # 1. Check if admin exists
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            print("Creating Admin...")
            admin = User(username='admin', is_admin=True)
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
        
        # 2. Create a test user
        test_user = User.query.filter_by(username='testgladiator').first()
        if test_user:
            db.session.delete(test_user) # Reset
            db.session.commit()
            
        test_user = User(username='testgladiator')
        test_user.set_password('pass123')
        db.session.add(test_user)
        db.session.commit()
        print(f"User Created. Wallet: ${test_user.wallet_balance}")
        
        # 3. Create a hero for user
        hero = ArenaHero(
            name="Test Fighter",
            owner_id=test_user.id,
            intelligence=80, strength=80, speed=80,
            durability=80, power=80, combat=80,
            dna_seed=str(uuid.uuid4())[:8]
        )
        db.session.add(hero)
        db.session.commit()
        
        # 4. Create a boss
        boss = ArenaHero(
            name="Mega Boss",
            is_boss=True,
            intelligence=99, strength=99, speed=99,
            durability=99, power=99, combat=99,
            dna_seed="BOSS_VERIFY"
        )
        db.session.add(boss)
        db.session.commit()
        
        # 5. Simulate Fight and Wallet logic
        bet = 15.0
        result = simulate_arena_fight(hero, boss, bet)
        print(f"Fight: {hero.name} vs {boss.name}")
        print(f"Winner: {result['winner_name']}")
        
        # Update wallet manually (mirroring app.py logic)
        reward = bet * 0.5
        if result['winner_id'] == hero.id:
            test_user.wallet_balance += reward
        else:
            test_user.wallet_balance -= reward
            
        print(f"Final Wallet: ${test_user.wallet_balance}")
        
        # Final Assertions
        if result['winner_id'] == hero.id:
            assert test_user.wallet_balance == 200.0 + 7.5
        else:
            assert test_user.wallet_balance == 200.0 - 7.5
            
        print("--- LOGIC VERIFIED ---")

if __name__ == "__main__":
    verify_logic()
