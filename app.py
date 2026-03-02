from flask import Flask, render_template, request, jsonify, session
from models import db, Superhero, BattleRecord, User, ArenaHero, ArenaBattleRecord
from battle_engine import simulate_battle, simulate_team_battle
from arena_engine import calculate_combat_dna, simulate_arena_fight, calculate_hero_price_by_experience, get_mercenary_guild
import os
import random
import uuid

app = Flask(__name__)
app.secret_key = 'super-secret-key-for-arena' # Needed for sessions
# Absolute path for the database to ensure consistency
base_dir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(base_dir, 'superheroes.db')}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/roster')
def roster():
    return render_template('roster.html')

@app.route('/team-battle')
def team_battle_page():
    return render_template('team_battle.html')

@app.route('/archive')
def archive():
    return render_template('archive.html')

@app.route('/arena')
def arena_page():
    return render_template('arena.html')

@app.route('/admin')
def admin_page():
    # Only allow if logged in and is_admin
    user_id = session.get('user_id')
    if not user_id: return "Access Denied", 403
    user = User.query.get(user_id)
    if not user or not user.is_admin: return "Access Denied", 403
    return render_template('admin.html')

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/creator')
def creator():
    return render_template('creator.html')

@app.route('/analytics')
def analytics_page():
    return render_template('analytics.html')

@app.route('/api/search')
def search_heroes():
    query = request.args.get('q', '')
    if len(query) < 2:
        return jsonify([])
    
    heroes = Superhero.query.filter(Superhero.name.ilike(f'%{query}%')).limit(10).all()
    return jsonify([hero.to_dict() for hero in heroes])

@app.route('/api/all-heroes')
def all_heroes():
    # Only return official heroes for the main roster
    heroes = Superhero.query.filter(Superhero.publisher != 'Custom').all()
    return jsonify([hero.to_dict() for hero in heroes])

@app.route('/api/custom-heroes')
def get_custom_heroes():
    # Return user-created heroes for the "My Archive" page
    heroes = Superhero.query.filter(Superhero.publisher == 'Custom').all()
    return jsonify([hero.to_dict() for hero in heroes])

@app.route('/api/delete-hero/<int:hero_id>', methods=['DELETE'])
def delete_hero(hero_id):
    hero = Superhero.query.get(hero_id)
    if not hero:
        return jsonify({"error": "Hero not found"}), 404
    if hero.publisher != 'Custom':
        return jsonify({"error": "Cannot delete official heroes"}), 403
    
    db.session.delete(hero)
    db.session.commit()
    return jsonify({"success": True})

@app.route('/api/battle', methods=['POST'])
def battle():
    try:
        data = request.json
        hero1_id = data.get('hero1')
        hero2_id = data.get('hero2')
        situation = data.get('situation', 'Neutral')
        prep_time = data.get('prep_time', False)
        swap1 = data.get('swap1', False)
        swap2 = data.get('swap2', False)
        
        hero1 = Superhero.query.get(hero1_id)
        hero2 = Superhero.query.get(hero2_id)
        
        if not hero1 or not hero2:
            return jsonify({"error": "Hero not found"}), 404
            
        result = simulate_battle(hero1, hero2, situation, prep_time, swap1, swap2)
        
        # Save to BattleRecord
        winner_id = result['winner']['id']
        new_record = BattleRecord(
            hero1_id=hero1_id,
            hero2_id=hero2_id,
            winner_id=winner_id,
            situation=situation
        )
        
        # Update win count robustly
        winner_hero = Superhero.query.get(winner_id)
        if winner_hero:
            if winner_hero.wins is None:
                winner_hero.wins = 0
            winner_hero.wins += 1
        
        db.session.add(new_record)
        db.session.commit()
        
        # Include record_id for voting
        result['record_id'] = new_record.id
        # Include Feats and Names in the result for visibility
        result['hero1_name'] = hero1.name
        result['hero2_name'] = hero2.name
        result['hero1_feats'] = hero1.feats
        result['hero2_feats'] = hero2.feats
        return jsonify(result)
    except Exception as e:
        print(f"Battle error: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Battle engine failed: {str(e)}"}), 500

@app.route('/api/vote', methods=['POST'])
def vote():
    data = request.json
    record_id = data.get('record_id')
    type = data.get('type') # 'agree' or 'disagree'
    
    record = BattleRecord.query.get(record_id)
    if not record:
        return jsonify({"error": "Record not found"}), 404
        
    if type == 'agree':
        record.votes_agree += 1
    else:
        record.votes_disagree += 1
    
    db.session.commit()
    return jsonify({"success": True, "agree": record.votes_agree, "disagree": record.votes_disagree})

@app.route('/api/analytics')
def get_analytics():
    # Top 5 Winners
    top_winners = Superhero.query.order_by(Superhero.wins.desc()).limit(5).all()
    # Recent Battles
    recent = BattleRecord.query.order_by(BattleRecord.timestamp.desc()).limit(10).all()
    
    return jsonify({
        "top_winners": [{"name": h.name, "wins": h.wins} for h in top_winners],
        "recent_battles": [b.to_dict() for b in recent]
    })

@app.route('/api/create-hero', methods=['POST'])
def create_hero():
    data = request.json
    try:
        new_hero = Superhero(
            name=data['name'],
            intelligence=int(data['intelligence']),
            strength=int(data['strength']),
            speed=int(data['speed']),
            durability=int(data['durability']),
            power=int(data['power']),
            combat=int(data['combat']),
            image_url=data.get('image_url', 'https://via.placeholder.com/250x350/111/ffde00?text=CUSTOM+HERO'),
            publisher="Custom",
            alignment=data.get('alignment', 'good'),
            weaknesses=data.get('weaknesses', ''),
            strengths=data.get('strengths', ''),
            feats=data.get('feats', '')
        )
        db.session.add(new_hero)
        db.session.commit()
        return jsonify({"success": True, "hero": new_hero.to_dict()})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400

@app.route('/api/team-battle', methods=['POST'])
def team_battle():
    try:
        data = request.json
        team1_ids = data.get('team1', [])
        team2_ids = data.get('team2', [])
        situation = data.get('situation', 'Neutral')
        
        # Filter out None values just in case IDs are invalid
        team1 = [h for h in (Superhero.query.get(hid) for hid in team1_ids) if h is not None]
        team2 = [h for h in (Superhero.query.get(hid) for hid in team2_ids) if h is not None]
        
        if not team1 or not team2:
            return jsonify({"error": "Teams cannot be empty or contain invalid heroes"}), 400
            
        result = simulate_team_battle(team1, team2, situation)
        return jsonify(result)
    except Exception as e:
        print(f"Team Battle error: {str(e)}")
        return jsonify({"error": str(e)}), 500

# Arena API Routes
@app.route('/api/arena/register', methods=['POST'])
def arena_register():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    if User.query.filter_by(username=username).first():
        return jsonify({"success": False, "error": "Username already exists"}), 400
        
    new_user = User(username=username, wallet_balance=200.0)
    new_user.set_password(password)
    # Check if first user and make admin
    if not User.query.first():
        new_user.is_admin = True
        
    db.session.add(new_user)
    db.session.commit()
    return jsonify({"success": True, "message": "Account created! You received $200 sign-in bonus."})

@app.route('/api/arena/login', methods=['POST'])
def arena_login():
    data = request.json
    user = User.query.filter_by(username=data.get('username')).first()
    if user and user.check_password(data.get('password')):
        session['user_id'] = user.id
        session['username'] = user.username
        return jsonify({"success": True, "user": user.to_dict()})
    return jsonify({"success": False, "error": "Invalid credentials"}), 401

@app.route('/api/arena/me')
def arena_me():
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Not logged in"}), 401
    user = User.query.get(user_id)
    return jsonify(user.to_dict())

@app.route('/api/arena/create-hero', methods=['POST'])
def arena_create_hero():
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    try:
        new_hero = ArenaHero(
            name=data['name'],
            owner_id=user_id,
            intelligence=int(data['intelligence']),
            strength=int(data['strength']),
            speed=int(data['speed']),
            durability=int(data['durability']),
            power=int(data['power']),
            combat=int(data['combat']),
            image_url=data.get('image_url', 'https://via.placeholder.com/250x350/111/ffde00?text=ARENA+HERO'),
            feats=data.get('feats', ''),
            weaknesses=data.get('weaknesses', ''),
            dna_seed=str(uuid.uuid4())[:8],
            is_boss=False
        )
        db.session.add(new_hero)
        db.session.commit()
        return jsonify({"success": True, "hero": new_hero.to_dict()})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400

@app.route('/api/arena/matchmake', methods=['POST'])
def arena_matchmake():
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    my_hero_id = data.get('hero_id')
    bet = float(data.get('bet', 10.0))
    
    if bet < 1.0 or bet > 15.0:
        return jsonify({"error": "Bet must be between 1 and 15 USD"}), 400
        
    user = User.query.get(user_id)
    if user.wallet_balance < bet:
        return jsonify({"error": "Insufficient funds"}), 400
        
    my_hero = ArenaHero.query.get(my_hero_id)
    if not my_hero or my_hero.owner_id != user_id:
        return jsonify({"error": "Invalid hero"}), 400

    # 1. Search for valid player opponents (not owned by me, not broke)
    opponents = ArenaHero.query.filter(ArenaHero.owner_id != user_id, ArenaHero.is_boss == False).all()
    
    valid_opponents = []
    for opp in opponents:
        opp_user = User.query.get(opp.owner_id)
        if opp_user and opp_user.wallet_balance >= bet:
            valid_opponents.append((opp, opp_user))
            
    opponent = None
    opponent_user = None
    
    if valid_opponents:
        # Match with another player's active roster
        opponent, opponent_user = random.choice(valid_opponents)
        
    # 2. Fallback to Admin Boss
    if not opponent:
        bosses = ArenaHero.query.filter_by(is_boss=True).all()
        if not bosses:
            return jsonify({"error": "Arena is empty. No opponents or Admin Bosses available!"}), 500
        opponent = random.choice(bosses)
        opponent_user = None # System/Admin account


    # 3. Conduct Fight
    result = simulate_arena_fight(my_hero, opponent, bet)
    
    # 4. Update hero stats (battles_fought for both, experience/wins for winner)
    my_hero.battles_fought += 1
    opponent.battles_fought += 1
    
    # 5. Update Wallets and Experience
    reward = result['reward']  # 50% of opponent's bet
    if result['winner_id'] == my_hero.id:
        user.wallet_balance += reward
        my_hero.battles_won += 1
        my_hero.experience += 5  # +5 XP per win
        opponent.experience = max(0, (opponent.experience or 0) - 5) # -5 XP per loss
        if opponent_user:
            opponent_user.wallet_balance -= reward
    else:
        user.wallet_balance -= reward
        opponent.battles_won += 1
        opponent.experience += 5  # +5 XP per win
        my_hero.experience = max(0, (my_hero.experience or 0) - 5) # -5 XP per loss
        if opponent_user:
            opponent_user.wallet_balance += reward
            
    # Auto-update prices if listed on the market
    if my_hero.price > 0:
        my_hero.price = calculate_hero_price_by_experience(my_hero.experience)
    if opponent.price > 0:
        opponent.price = calculate_hero_price_by_experience(opponent.experience)
            
    # 6. Record Battle
    new_record = ArenaBattleRecord(
        hero1_id=my_hero.id,
        hero2_id=opponent.id,
        winner_id=result['winner_id'],
        bet_amount=bet
    )
    db.session.add(new_record)
    db.session.commit()
    
    return jsonify({
        "success": True,
        "result": result,
        "new_balance": user.wallet_balance,
        "my_hero": my_hero.to_dict(),
        "opponent": opponent.to_dict(),
        "is_vs_boss": opponent.is_boss
    })

@app.route('/api/admin/create-boss', methods=['POST'])
def admin_create_boss():
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user or not user.is_admin:
        return jsonify({"error": "Unauthorized"}), 403
        
    data = request.json
    new_boss = ArenaHero(
        name=data['name'],
        owner_id=None,
        intelligence=int(data['intelligence']),
        strength=int(data['strength']),
        speed=int(data['speed']),
        durability=int(data['durability']),
        power=int(data['power']),
        combat=int(data['combat']),
        image_url=data.get('image_url'),
        feats=data.get('feats', ''),
        weaknesses=data.get('weaknesses', ''),
        dna_seed="BOSS_" + str(uuid.uuid4())[:8],
        is_boss=True
    )
    db.session.add(new_boss)
    db.session.commit()
    return jsonify({"success": True, "boss": new_boss.to_dict()})

@app.route('/api/arena/my-heroes')
def arena_my_heroes():
    user_id = session.get('user_id')
    if not user_id: return jsonify([])
    heroes = ArenaHero.query.filter_by(owner_id=user_id, is_boss=False).all()
    return jsonify([h.to_dict() for h in heroes])

@app.route('/api/arena/all-heroes-market')
def arena_all_heroes_market():
    """Get all heroes available for sale (price > 0)"""
    heroes_for_sale = ArenaHero.query.filter(ArenaHero.price > 0, ArenaHero.is_boss == False).all()
    return jsonify([h.to_dict() for h in heroes_for_sale])

@app.route('/api/arena/sell-hero/<int:hero_id>', methods=['POST'])
def arena_sell_hero(hero_id):
    """Put a hero up for sale"""
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    price = float(data.get('price', 0))
    
    if price < 10.0:
        return jsonify({"error": "Minimum sale price is $10"}), 400
    
    hero = ArenaHero.query.get(hero_id)
    if not hero or hero.owner_id != user_id or hero.is_boss:
        return jsonify({"error": "Cannot sell this hero"}), 403
    
    hero.price = price
    db.session.commit()
    return jsonify({"success": True, "message": f"Hero listed for sale at ${price}"})

@app.route('/api/arena/buy-hero/<int:hero_id>', methods=['POST'])
def arena_buy_hero(hero_id):
    """Purchase a hero from another player"""
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    user = User.query.get(user_id)
    hero = ArenaHero.query.get(hero_id)
    
    if not hero or hero.price <= 0:
        return jsonify({"error": "Hero not for sale"}), 404
    
    if hero.owner_id == user_id:
        return jsonify({"error": "You already own this hero"}), 400
    
    if user.wallet_balance < hero.price:
        return jsonify({"error": "Insufficient funds"}), 400
    
    seller = User.query.get(hero.owner_id)
    
    # Transfer ownership
    user.wallet_balance -= hero.price
    seller.wallet_balance += hero.price
    hero.owner_id = user_id
    hero.price = 0  # Remove from market
    
    db.session.commit()
    return jsonify({"success": True, "message": f"Purchased {hero.name} for ${hero.price}"})

@app.route('/api/arena/unlist-hero/<int:hero_id>', methods=['POST'])
def arena_unlist_hero(hero_id):
    """Remove a hero from sale"""
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    hero = ArenaHero.query.get(hero_id)
    if not hero or hero.owner_id != user_id:
        return jsonify({"error": "Cannot unlist this hero"}), 403
    
    hero.price = 0
    db.session.commit()
    return jsonify({"success": True, "message": "Hero unlisted from sale"})

@app.route('/api/arena/mercenaries')
def arena_mercenaries():
    """Get list of pre-generated heroes available for quick recruitment"""
    return jsonify(get_mercenary_guild())

@app.route('/api/arena/recruit-mercenary', methods=['POST'])
def arena_recruit_mercenary():
    """Recruit a pre-generated hero from the mercenary guild"""
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    template_name = data.get('name')  # Matches frontend name
    custom_name = data.get('custom_name')
    
    guild = get_mercenary_guild()
    hero_template = None
    for h in guild:
        if h['name'] == template_name:
            hero_template = h
            break
    
    if not hero_template:
        return jsonify({"error": "Invalid hero template"}), 400
    
    # Create hero from template
    hero_name = custom_name if custom_name else hero_template['name']
    stats = hero_template['stats']
    
    new_hero = ArenaHero(
        name=hero_name,
        owner_id=user_id,
        intelligence=stats['intelligence'],
        strength=stats['strength'],
        speed=stats['speed'],
        durability=stats['durability'],
        power=stats['power'],
        combat=stats['combat'],
        image_url=hero_template['image'],
        dna_seed=str(uuid.uuid4())[:8],
        is_boss=False
    )
    db.session.add(new_hero)
    db.session.commit()
    
    return jsonify({"success": True, "hero": new_hero.to_dict()})

@app.route('/api/arena/hero-price/<int:hero_id>')
def arena_get_hero_price(hero_id):
    """Calculate selling price for a hero based on experience level"""
    hero = ArenaHero.query.get(hero_id)
    if not hero:
        return jsonify({"error": "Hero not found"}), 404
    
    price = calculate_hero_price_by_experience(hero.experience)
    return jsonify({
        "hero_id": hero.id,
        "hero_name": hero.name,
        "experience": hero.experience,
        "suggested_price": price
    })

@app.route('/api/arena/auto-price-hero/<int:hero_id>', methods=['POST'])
def arena_auto_price_hero(hero_id):
    """Automatically list hero for sale at experience-based price"""
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    hero = ArenaHero.query.get(hero_id)
    if not hero or hero.owner_id != user_id or hero.is_boss:
        return jsonify({"error": "Cannot list this hero"}), 403
    
    price = calculate_hero_price_by_experience(hero.experience)
    hero.price = price
    db.session.commit()
    
    return jsonify({"success": True, "price": price, "message": f"Hero listed at ${price}"})

@app.route('/api/arena/stats')
def arena_stats():
    """Get global arena statistics"""
    total_battles = ArenaBattleRecord.query.count()
    total_users = User.query.filter_by(is_admin=False).count()
    total_heroes = ArenaHero.query.filter_by(is_boss=False).count()
    
    # Top heroes by experience
    top_heroes = ArenaHero.query.filter_by(is_boss=False).order_by(ArenaHero.experience.desc()).limit(10).all()
    
    # Top players by wallet balance
    top_players = User.query.filter_by(is_admin=False).order_by(User.wallet_balance.desc()).limit(10).all()
    
    return jsonify({
        "total_battles": total_battles,
        "total_users": total_users,
        "total_heroes": total_heroes,
        "top_heroes": [
            {"name": h.name, "experience": h.experience, "battles_won": h.battles_won}
            for h in top_heroes
        ],
        "top_players": [
            {"username": p.username, "wallet_balance": p.wallet_balance}
            for p in top_players
        ]
    })

@app.route('/api/arena/logout', methods=['POST'])
def arena_logout():
    """Logout the current user"""
    session.clear()
    return jsonify({"success": True})

@app.route('/api/admin/bosses')
def admin_list_bosses():
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user or not user.is_admin:
        return jsonify({"error": "Unauthorized"}), 403
    bosses = ArenaHero.query.filter_by(is_boss=True).all()
    return jsonify([b.to_dict() for b in bosses])

@app.route('/api/admin/delete-boss/<int:boss_id>', methods=['DELETE'])
def admin_delete_boss(boss_id):
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user or not user.is_admin:
        return jsonify({"error": "Unauthorized"}), 403
    boss = ArenaHero.query.get(boss_id)
    if boss:
        db.session.delete(boss)
        db.session.commit()
    return jsonify({"success": True})

if __name__ == '__main__':
    with app.app_context():
        # Force table creation for new schema
        db.create_all()
    app.run(debug=True, port=5000)
