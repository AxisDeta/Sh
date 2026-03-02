import random

def get_base_score(hero):
    """Calculates the raw average of all 6 powerstats."""
    return (hero.intelligence + hero.strength + hero.speed + 
            hero.durability + hero.power + hero.combat) / 6.0

def simulate_battle(hero1, hero2, situation="Neutral", prep_time=False, swap1=False, swap2=False):
    """
    Simulates a 1v1 battle with deep statistical and mathematical reasoning.
    """
    log = []
    reasons = []
    
    # Hero Traits (Factual modifiers)
    mod1 = 1.0
    mod2 = 1.0

    # 0. Alignment Swap Logic (Factual behavioral shifts)
    def apply_swap(hero, is_swapped, current_mod):
        if not is_swapped: return current_mod, hero.intelligence
        
        # Good -> Evil: Ruthless Efficiency
        if hero.alignment == 'good':
            log.append(f"MORAL RESTRAINT LIFTED: {hero.name} has abandoned their code. Lethality increased by 15%, technique (Combat) reduced by 15% due to rage.")
            reasons.append(f"RUTHLESSNESS: {hero.name} is no longer fighting to incapacitate, but to destroy.")
            # Strength/Speed/Power get inherent 1.15x boost in the final score calculation phase
            return current_mod * 1.15, hero.intelligence
        
        # Evil -> Good: Protective Discipline
        else:
            log.append(f"HEROIC REDEMPTION: {hero.name} is fighting with restraint. Durability/Intelligence increased by 15%, raw Power output dampened by 15%.")
            reasons.append(f"RESTRAINT: {hero.name} is prioritizing defense and minimizing collateral damage.")
            return current_mod * 0.85, int(hero.intelligence * 1.15)

    mod1, h1_intel = apply_swap(hero1, swap1, mod1)
    mod2, h2_intel = apply_swap(hero2, swap2, mod2)

    # 1. Prep Time Logic (Intelligence Boost)
    
    if prep_time:
        h1_intel = min(100, int(h1_intel * 1.5))
        h2_intel = min(100, int(h2_intel * 1.5))
        log.append("TACTICAL PREPARATION: Both combatants have optimized gear and battlefield intel.")
        reasons.append(f"PREP TIME: {hero1.name} and {hero2.name} have reached peak tactical efficiency (INT boosted).")

    # Base Stats
    stats1 = [h1_intel, hero1.strength, hero1.speed, hero1.durability, hero1.power, hero1.combat]
    stats2 = [h2_intel, hero2.strength, hero2.speed, hero2.durability, hero2.power, hero2.combat]
    
    score1 = sum(stats1) / 6.0
    score2 = sum(stats2) / 6.0
    
    log.append(f"INITIATING COMBAT ANALYSIS: {hero1.name} vs {hero2.name}")
    log.append(f"ENVIRONMENT: {situation}")
    
    mod1 = 1.0
    mod2 = 1.0
    
    # 1. Physical Overmatch (Strength vs Durability)
    if hero1.strength > hero2.durability * 1.5:
        diff_ratio = round(hero1.strength / max(1, hero2.durability), 2)
        reasons.append(f"PHYSICAL OVERMATCH: {hero1.name}'s Strength ({hero1.strength}) is {diff_ratio}x greater than {hero2.name}'s Durability ({hero2.durability}). {hero2.name} cannot structurally withstand the impact forces.")
        mod1 += 0.2
    elif hero2.strength > hero1.durability * 1.5:
        diff_ratio = round(hero2.strength / max(1, hero1.durability), 2)
        reasons.append(f"PHYSICAL OVERMATCH: {hero2.name}'s Strength ({hero2.strength}) is {diff_ratio}x greater than {hero1.name}'s Durability ({hero1.durability}). {hero1.name}'s defenses are mathematically insufficient.")
        mod2 += 0.2

    # 2. Combat Speed & Evasion (Speed vs Combat)
    if hero1.speed > hero2.combat + 20:
        reasons.append(f"SPEED BLITZ: {hero1.name}'s Speed ({hero1.speed}) far exceeds {hero2.name}'s Combat reactions ({hero2.combat}), allowing for unanswerable strikes.")
        mod1 += 0.15
    elif hero2.speed > hero1.combat + 20:
        reasons.append(f"SPEED BLITZ: {hero2.name}'s Speed ({hero2.speed}) far exceeds {hero1.name}'s Combat reactions ({hero1.combat}), rendering {hero1.name} unable to mount a defense.")
        mod2 += 0.15

    # 3. Tactical Superiority (Intelligence)
    if hero1.intelligence > hero2.intelligence + 30:
        reasons.append(f"STRATEGIC DOMINANCE: {hero1.name}'s genius-level intellect ({hero1.intelligence}) vs {hero2.name} ({hero2.intelligence}) allowed for 100% predictive modeling of the fight.")
        mod1 += 0.2
    elif hero2.intelligence > hero1.intelligence + 30:
        reasons.append(f"STRATEGIC DOMINANCE: {hero2.name}'s superior mind ({hero2.intelligence}) completely dismantled {hero1.name}'s predictable tactics ({hero1.intelligence}).")
        mod2 += 0.2

    # 4. Situational Modifiers
    if situation == "Urban" and hero1.strengths and "Master Strategist" in hero1.strengths:
        mod1 += 0.1
        log.append(f"TACTICAL ADVANTAGE: {hero1.name} utilizes metropolitan infrastructure to gain high ground.")
    if situation == "Underwater":
        if hero1.strengths and "Underwater Combat" in hero1.strengths: mod1 += 0.5
        else: mod1 -= 0.3
        if hero2.strengths and "Underwater Combat" in hero2.strengths: mod2 += 0.5
        else: mod2 -= 0.3

    # 5. Weakness Exploitation
    if hero1.weaknesses and "Kryptonite" in hero1.weaknesses and h2_intel > 70:
        reasons.append(f"WEAKNESS EXPLOITED: {hero2.name} identified and utilized Kryptonite radiation, reducing {hero1.name}'s cellular efficiency by 75%.")
        mod1 *= 0.25
    if hero2.weaknesses and "Kryptonite" in hero2.weaknesses and h1_intel > 70:
        reasons.append(f"WEAKNESS EXPLOITED: {hero1.name} deployed a concentrated dose of Kryptonite, neutralizing {hero2.name}'s Viltrumite/Kryptonian physiology.")
        mod2 *= 0.25

    final1 = score1 * mod1
    final2 = score2 * mod2
    
    winner = hero1 if final1 > final2 else hero2
    loser = hero2 if winner == hero1 else hero1
    
    if not reasons:
        reasons.append(f"STATISTICAL EDGE: {winner.name} holds an aggregate power differential of {round(abs(final1-final2), 2)} points over {loser.name}.")

    log.append(f"FINAL SCORE: {hero1.name} [{round(final1, 2)}] | {hero2.name} [{round(final2, 2)}]")
    log.append(f"OUTCOME: {winner.name} is the statistically certain victor.")

    return {
        "winner": winner.to_dict(),
        "loser": loser.to_dict(),
        "score1": round(final1, 2),
        "score2": round(final2, 2),
        "tier1": hero1.get_tier(),
        "tier2": hero2.get_tier(),
        "log": log,
        "victory_reason": " ".join(reasons)
    }

def simulate_team_battle(team1, team2, situation="Neutral"):
    """
    Simulates a battle between two teams of superheroes.
    Mathematical model: Aggregates team stats with synergy bonuses.
    """
    def get_team_stats(team):
        agg = {
            "int": sum(h.intelligence for h in team),
            "str": sum(h.strength for h in team),
            "spd": sum(h.speed for h in team),
            "dur": sum(h.durability for h in team),
            "pwr": sum(h.power for h in team),
            "cbt": sum(h.combat for h in team)
        }
        count = len(team)
        return {k: v/count for k, v in agg.items()}, sum(agg.values()) / 6.0

    stats1, score1 = get_team_stats(team1)
    stats2, score2 = get_team_stats(team2)
    
    log = [f"TEAM COMBAT INITIALIZED: Team A ({len(team1)} heroes) vs Team B ({len(team2)} heroes)"]
    log.append(f"SITUATION: {situation}")
    
    reasons = []
    
    # Synergy Logic (Shared publisher or alignment)
    synergy1 = 1.0 + (0.05 * (len(set(h.publisher for h in team1)) == 1))
    synergy2 = 1.0 + (0.05 * (len(set(h.publisher for h in team2)) == 1))
    
    if synergy1 > 1.0: log.append("TEAM A SYNERGY: Unit cohesion established via shared operational history.")
    if synergy2 > 1.0: log.append("TEAM B SYNERGY: Mutual tactical understanding detected.")

    # Team Comparison
    if stats1['str'] > stats2['dur'] * 1.3:
        reasons.append(f"Team A's frontline strength ({round(stats1['str'], 2)}) overwhelmed Team B's collective durability ({round(stats2['dur'], 2)}).")
    elif stats2['str'] > stats1['dur'] * 1.3:
        reasons.append(f"Team B's offensive power ({round(stats2['str'], 2)}) breached Team A's defensive line ({round(stats1['dur'], 2)}).")

    final1 = score1 * synergy1
    final2 = score2 * synergy2
    
    win_team = "Team A" if final1 > final2 else "Team B"
    winner_objs = [h.to_dict() for h in (team1 if final1 > final2 else team2)]
    
    if not reasons:
        reasons.append(f"The conflict was resolved via total power output: {win_team} achieved a {round(abs(final1-final2), 2)} point superiority.")

    return {
        "winner_team": win_team,
        "winners": winner_objs,
        "score1": round(final1, 2),
        "score2": round(final2, 2),
        "log": log,
        "victory_reason": " ".join(reasons)
    }
