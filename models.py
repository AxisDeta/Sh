from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(128))
    wallet_balance = db.Column(db.Float, default=200.0) # $200 Sign-in reward
    is_admin = db.Column(db.Boolean, default=False)
    
    heroes = db.relationship('ArenaHero', backref='owner', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'wallet_balance': self.wallet_balance,
            'is_admin': self.is_admin
        }

class ArenaHero(db.Model):
    __tablename__ = 'arena_heroes'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True) # Null for Admin Bosses
    
    # Raw Input Stats (0-100)
    intelligence = db.Column(db.Integer, default=0)
    strength = db.Column(db.Integer, default=0)
    speed = db.Column(db.Integer, default=0)
    durability = db.Column(db.Integer, default=0)
    power = db.Column(db.Integer, default=0)
    combat = db.Column(db.Integer, default=0)
    
    # DNA / Seed for anti-cheat engine
    dna_seed = db.Column(db.String(100))
    image_url = db.Column(db.String(255))
    is_boss = db.Column(db.Boolean, default=False)
    
    # Experience and Battle Stats
    experience = db.Column(db.Integer, default=0)  # Gained from battles
    battles_fought = db.Column(db.Integer, default=0)  # Total matches
    battles_won = db.Column(db.Integer, default=0)  # Wins for experience bonus
    price = db.Column(db.Float, default=0.0)  # Price if being sold
    
    # Character Background
    feats = db.Column(db.Text, default='')  # Special abilities/accomplishments
    weaknesses = db.Column(db.Text, default='')  # Known weaknesses
    mercenary_template = db.Column(db.String(100), nullable=True)  # Tracks which mercenary template this came from

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'owner_id': self.owner_id,
            'intelligence': self.intelligence,
            'strength': self.strength,
            'speed': self.speed,
            'durability': self.durability,
            'power': self.power,
            'combat': self.combat,
            'image_url': self.image_url,
            'is_boss': self.is_boss,
            'experience': self.experience,
            'battles_fought': self.battles_fought,
            'battles_won': self.battles_won,
            'price': self.price,
            'feats': self.feats,
            'weaknesses': self.weaknesses,
            'mercenary_template': self.mercenary_template
        }

class ArenaBattleRecord(db.Model):
    __tablename__ = 'arena_battles'
    id = db.Column(db.Integer, primary_key=True)
    hero1_id = db.Column(db.Integer, db.ForeignKey('arena_heroes.id'))
    hero2_id = db.Column(db.Integer, db.ForeignKey('arena_heroes.id'))
    winner_id = db.Column(db.Integer, db.ForeignKey('arena_heroes.id'))
    bet_amount = db.Column(db.Float, default=0.0)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    
    hero1 = db.relationship('ArenaHero', foreign_keys=[hero1_id])
    hero2 = db.relationship('ArenaHero', foreign_keys=[hero2_id])
    winner = db.relationship('ArenaHero', foreign_keys=[winner_id])


class UserProgress(db.Model):
    __tablename__ = 'user_progress'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    season_id = db.Column(db.String(20), default='S1')
    rank_points = db.Column(db.Integer, default=0)
    rank_tier = db.Column(db.String(20), default='Bronze')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class LoginAuditLog(db.Model):
    __tablename__ = 'login_audit_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    username_attempt = db.Column(db.String(80))
    ip_address = db.Column(db.String(64))
    user_agent = db.Column(db.String(255))
    success = db.Column(db.Boolean, default=False)
    reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class PasswordResetToken(db.Model):
    __tablename__ = 'password_reset_tokens'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    token_hash = db.Column(db.String(64), index=True, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class EconomyLedger(db.Model):
    __tablename__ = 'economy_ledger'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    hero_id = db.Column(db.Integer, db.ForeignKey('arena_heroes.id'), nullable=True)
    event_type = db.Column(db.String(50), nullable=False)
    amount = db.Column(db.Float, default=0.0)
    balance_before = db.Column(db.Float, default=0.0)
    balance_after = db.Column(db.Float, default=0.0)
    note = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SecurityAuditLog(db.Model):
    __tablename__ = 'security_audit_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    hero_id = db.Column(db.Integer, db.ForeignKey('arena_heroes.id'), nullable=True)
    severity = db.Column(db.String(20), default='low')
    category = db.Column(db.String(50), default='anti_cheat')
    details = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class StoreTransaction(db.Model):
    __tablename__ = 'store_transactions'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    provider = db.Column(db.String(30), default='paystack', nullable=False)
    reference = db.Column(db.String(120), unique=True, nullable=False, index=True)
    sku = db.Column(db.String(80), nullable=False)
    currency = db.Column(db.String(10), default='USD')
    amount_cents = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(30), default='pending', nullable=False)
    fulfilled = db.Column(db.Boolean, default=False, nullable=False)
    provider_payload = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class UserInventory(db.Model):
    __tablename__ = 'user_inventory'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    item_key = db.Column(db.String(80), nullable=False)
    item_type = db.Column(db.String(40), nullable=False)
    quantity = db.Column(db.Integer, default=1, nullable=False)
    metadata_json = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'item_key', name='uq_user_inventory_item'),
    )


class UserBattlePass(db.Model):
    __tablename__ = 'user_battle_pass'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    season_id = db.Column(db.String(20), default='S1', nullable=False)
    tier = db.Column(db.String(20), default='standard', nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class OAuthIdentity(db.Model):
    __tablename__ = 'oauth_identities'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    provider = db.Column(db.String(30), nullable=False)  # e.g., google
    provider_user_id = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('provider', 'provider_user_id', name='uq_provider_identity'),
    )

class Superhero(db.Model):
    __tablename__ = 'superheroes'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), index=True)
    slug = db.Column(db.String(100), index=True)
    intelligence = db.Column(db.Integer, default=0)
    strength = db.Column(db.Integer, default=0)
    speed = db.Column(db.Integer, default=0)
    durability = db.Column(db.Integer, default=0)
    power = db.Column(db.Integer, default=0)
    combat = db.Column(db.Integer, default=0)
    publisher = db.Column(db.String(100))
    alignment = db.Column(db.String(50))
    gender = db.Column(db.String(20))
    race = db.Column(db.String(50))
    weaknesses = db.Column(db.Text)
    strengths = db.Column(db.Text)
    feats = db.Column(db.Text)
    image_url = db.Column(db.String(255))
    wins = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'intelligence': self.intelligence or 0,
            'strength': self.strength or 0,
            'speed': self.speed or 0,
            'durability': self.durability or 0,
            'power': self.power or 0,
            'combat': self.combat or 0,
            'publisher': self.publisher,
            'alignment': self.alignment,
            'weaknesses': self.weaknesses,
            'strengths': self.strengths,
            'feats': self.feats,
            'image_url': self.image_url,
            'wins': self.wins or 0,
            'tier': self.get_tier()
        }

    def get_tier(self):
        stats = [
            self.intelligence or 0,
            self.strength or 0,
            self.speed or 0,
            self.durability or 0,
            self.power or 0,
            self.combat or 0
        ]
        total = sum(stats)
        if total < 280: return "Street Level"
        if total < 450: return "Global / Metahuman"
        if total < 550: return "Herald / Cosmic"
        return "Abstract / God Tier"

class BattleRecord(db.Model):
    __tablename__ = 'battle_records'
    id = db.Column(db.Integer, primary_key=True)
    hero1_id = db.Column(db.Integer, db.ForeignKey('superheroes.id'))
    hero2_id = db.Column(db.Integer, db.ForeignKey('superheroes.id'))
    winner_id = db.Column(db.Integer, db.ForeignKey('superheroes.id'))
    situation = db.Column(db.String(100))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    
    votes_agree = db.Column(db.Integer, default=0)
    votes_disagree = db.Column(db.Integer, default=0)
    
    hero1 = db.relationship('Superhero', foreign_keys=[hero1_id])
    hero2 = db.relationship('Superhero', foreign_keys=[hero2_id])
    winner = db.relationship('Superhero', foreign_keys=[winner_id])

    def to_dict(self):
        return {
            'id': self.id,
            'hero1': self.hero1.name if self.hero1 else "Unknown",
            'hero2': self.hero2.name if self.hero2 else "Unknown",
            'winner': self.winner.name if self.winner else "Unknown",
            'votes_agree': self.votes_agree,
            'votes_disagree': self.votes_disagree
        }


