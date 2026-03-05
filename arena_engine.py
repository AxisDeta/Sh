import hashlib
import math

def calculate_combat_dna(hero, seed_salt="arena_v1"):
    """
    Calculates the 'Combat DNA' of a hero using non-linear math.
    This prevents users from simply 'maxing out' stats to win.
    Experienced heroes get a multiplier bonus to their combat rating.
    """
    # Create a unique seed for this hero based on their name and stats
    seed_string = f"{hero.name}_{hero.intelligence}_{hero.strength}_{hero.speed}_{hero.dna_seed}_{seed_salt}"
    hash_val = int(hashlib.sha256(seed_string.encode()).hexdigest(), 16)
    
    # Extract 6 'Variance Factors' from the hash (value between 0.8 and 1.2)
    def get_variance(offset):
        # Use a slice of the hash
        slice_val = (hash_val >> (offset * 8)) & 0xFF
        return 0.8 + (slice_val / 255.0) * 0.4

    # Apply non-linear scaling to raw stats
    # We use a Sigmoid-like function to ensure diminishing returns on high stats
    def scale_stat(val, variance):
        # normalize 0-100 to 0.5-1.5 range non-linearly
        scaled = 1.0 / (1.0 + math.exp(-0.05 * (val - 50)))
        return scaled * variance

    intel_dna = scale_stat(hero.intelligence, get_variance(0))
    str_dna = scale_stat(hero.strength, get_variance(1))
    spd_dna = scale_stat(hero.speed, get_variance(2))
    dur_dna = scale_stat(hero.durability, get_variance(3))
    pwr_dna = scale_stat(hero.power, get_variance(4))
    cbt_dna = scale_stat(hero.combat, get_variance(5))

    # Calculate Aggregate Combat Rating (ACR)
    # Different archetypes are weighted differently
    # e.g., Speed + Combat = Evasion mastery
    acr = (
        (intel_dna * 1.2) + 
        (str_dna * 1.0) + 
        (spd_dna * 1.1) + 
        (dur_dna * 1.3) + 
        (pwr_dna * 1.5) + 
        (cbt_dna * 1.4)
    ) / 6.0
    
    # Apply experience multiplier (0.5% per experience level, capped at 2.0x)
    experience_multiplier = 1.0
    if hasattr(hero, 'experience') and hero.experience > 0:
        experience_multiplier = min(1.0 + (hero.experience * 0.005), 2.0)

    return {
        "acr": round(acr * experience_multiplier * 100, 2),
        "experience_multiplier": round(experience_multiplier, 3),
        "dna_stats": {
            "intel": round(intel_dna, 3),
            "str": round(str_dna, 3),
            "spd": round(spd_dna, 3),
            "dur": round(dur_dna, 3),
            "pwr": round(pwr_dna, 3),
            "cbt": round(cbt_dna, 3)
        }
    }

def simulate_arena_fight(hero1, hero2, bet_amount, replay_seed=None):
    """
    Simulates a high-stakes arena fight using Combat DNA.
    Returns the winner and the calculated scores.
    Winners gain experience points.

    Currency Logic:
    - Winner gains: 50% of opponent's bet amount
    - Loser loses: 50% of their bet amount
    """
    dna1 = calculate_combat_dna(hero1)
    dna2 = calculate_combat_dna(hero2)

    score1 = dna1['acr']
    score2 = dna2['acr']

    # Deterministic replay-friendly variance when replay_seed is provided.
    import random
    if replay_seed is None:
        rng = random.Random()
        replay_seed = hashlib.sha256(f"{hero1.id}:{hero2.id}:{bet_amount}:{random.random()}".encode()).hexdigest()[:16]
    else:
        rng = random.Random(str(replay_seed))

    score1 += rng.uniform(-5, 5)
    score2 += rng.uniform(-5, 5)

    winner = hero1 if score1 > score2 else hero2
    loser = hero2 if winner == hero1 else hero1

    reward = bet_amount * 0.5

    return {
        "winner_id": winner.id,
        "winner_name": winner.name,
        "winner_img": winner.image_url,
        "loser_id": loser.id,
        "loser_name": loser.name,
        "loser_img": loser.image_url,
        "score1": round(score1, 2),
        "score2": round(score2, 2),
        "bet": bet_amount,
        "reward": round(reward, 2),
        "dna1_multiplier": round(dna1['experience_multiplier'], 3),
        "dna2_multiplier": round(dna2['experience_multiplier'], 3),
        "replay_seed": str(replay_seed)
    }


def calculate_hero_price_by_experience(experience_level):
    """
    Calculate hero price based on experience level.
    Base price: $20
    Price increase: $0.50 per experience point (capped at $500)
    """
    base_price = 20.0
    price = base_price + (experience_level * 0.5)
    return round(min(price, 500.0), 2)

def get_mercenary_guild():
    """
    Returns a list of pre-generated hero templates for quick recruitment.
    These are archetypes that players can instantly recruit.
    """
    return [
        {
            "name": "Cyber Ninja",
            "description": "Swift and deadly operative",
            "stats": {"intelligence": 75, "strength": 60, "speed": 85, "durability": 65, "power": 70, "combat": 80},
            "image": "/static/img/custom/cyber_ninja.png"
        },
        {
            "name": "Iron Tank",
            "description": "Unstoppable juggernaut",
            "stats": {"intelligence": 55, "strength": 90, "speed": 45, "durability": 95, "power": 85, "combat": 70},
            "image": "https://api.dicebear.com/7.x/bottts/svg?seed=IronTank&baseColor=ff0000"
        },
        {
            "name": "Arcane Sorcerer",
            "description": "Mystical spell weaver",
            "stats": {"intelligence": 95, "strength": 50, "speed": 70, "durability": 60, "power": 95, "combat": 65},
            "image": "https://api.dicebear.com/7.x/bottts/svg?seed=Sorcerer&baseColor=ff007f"
        },
        {
            "name": "Ghost Assassin",
            "description": "Silent and lethal phantom",
            "stats": {"intelligence": 80, "strength": 75, "speed": 90, "durability": 55, "power": 75, "combat": 85},
            "image": "https://api.dicebear.com/7.x/bottts/svg?seed=Assassin&baseColor=00c8ff"
        },
        {
            "name": "Void Berserker",
            "description": "Raging warrior of chaos",
            "stats": {"intelligence": 60, "strength": 95, "speed": 75, "durability": 80, "power": 90, "combat": 85},
            "image": "https://api.dicebear.com/7.x/bottts/svg?seed=Berserker&baseColor=ff6b6b"
        },
        {
            "name": "Sentinel Guardian",
            "description": "Protective balanced fighter",
            "stats": {"intelligence": 70, "strength": 75, "speed": 70, "durability": 80, "power": 75, "combat": 75},
            "image": "https://via.placeholder.com/250x350/1a0a2e/ffff00?text=SENTINEL"
        }
    ]
