# Battle Arena Game Mode Implementation Plan

This plan outlines the steps to implement a new "Battle Arena" feature where users can create characters, bet virtual currency, and fight other user-created heroes (or admin characters).

## User Review Required

> [!IMPORTANT]
> - **Anti-Cheat Engine**: We will implement a non-linear scaling system for stats using a cryptographic seed derived from the character name and timestamp to prevent stat manipulation.
> - **Virtual Currency**: Users will start with a default balance. All bets are virtual and follow the 50% gain/loss logic requested.
> - **Sign-in Reward**: Every new user will automatically receive a \$200 virtual credit upon sign-in to start their arena career.
> - **Arena UI Overhaul**: Redesign arena.html with a premium "Cyberpunk/Gladiator" aesthetic using glassmorphism, animations, and high-quality gradients.
> - **Quick Recruit System**: Implement a "Mercenary Guild" where users can select pre-generated names/stats to recruit heroes instantly.
> - **Admin characters**: Admin (me) can create high-tier characters to match against users when no other opponents are available.

## Proposed Changes

### Database & Models
#### [MODIFY] [models.py](file:///c:/Users/adm/.vscode/SuperHeroBattle/models.py)
- Add [User](file:///c:/Users/adm/.vscode/SuperHeroBattle/models.py#7-30) model with `username`, `password_hash`, and `wallet_balance`.
- Add [ArenaHero](file:///c:/Users/adm/.vscode/SuperHeroBattle/models.py#31-64) model (stats, seed, owner_id).
- Add [ArenaBattle](file:///c:/Users/adm/.vscode/SuperHeroBattle/templates/arena.html#334-360) model to track bets and results.

### Backend Logic
#### [NEW] [arena_engine.py](file:///c:/Users/adm/.vscode/SuperHeroBattle/arena_engine.py)
- Implement the `compute_dna_stats` function (Non-linear mapping from raw input to battlefield effectiveness).
- Handle matchmaking logic (Check for available user characters, fallback to Admin characters).
- Handle currency transactions (Winner takes bet + 50% of opponent's bet).

### API Endpoints
#### [MODIFY] [app.py](file:///c:/Users/adm/.vscode/SuperHeroBattle/app.py)
- Add `/api/arena/create-user` (simple login/signup).
- Add `/api/arena/create-hero` (using DNA engine).
- Add `/api/arena/matchmake` (Find opponent + trigger battle).
- Add `/api/admin/create-boss` (Admin character creation).

### Frontend UI
#### [NEW] [arena.html](file:///c:/Users/adm/.vscode/SuperHeroBattle/templates/arena.html)
- Main arena dashboard: User stats, wallet, hero creation.
- Matchmaking status view.
- Battle animation and result display.

#### [NEW] [admin.html](file:///c:/Users/adm/.vscode/SuperHeroBattle/templates/admin.html)
- Admin dashboard to manage "Boss" characters and view global stats.

## Verification Plan

### Automated Tests
- Test currency logic: Verify `Winner = Bet + (0.5 * OpponentBet)` and `Loser = 0.5 * Bet`.
- Test DNA engine: Ensure changing a single stat bit results in a predictable but complex shift in power (no linear cheating).

### Manual Verification
- Create 2 users, have them match, and verify wallet updates.
- Match a user against an Admin "Boss" and verify logic.


Also the more a character is used the higher their chances of winning matches(through experience)
Also users can buy and sell characters, priced by experience level