from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from models import db, Superhero, BattleRecord, User, ArenaHero, ArenaBattleRecord, UserProgress, LoginAuditLog, PasswordResetToken, EconomyLedger, SecurityAuditLog, OAuthIdentity
from battle_engine import simulate_battle, simulate_team_battle
from arena_engine import calculate_combat_dna, simulate_arena_fight, calculate_hero_price_by_experience, get_mercenary_guild
import os
import random
import uuid
import time
import threading
import re
import hashlib
import json
import secrets
import smtplib
import requests
from datetime import datetime, timedelta
from email.message import EmailMessage
from urllib.parse import urlencode
from sqlalchemy import text

try:
    import redis
except Exception:
    redis = None


def _load_local_env_file(path='.env'):
    env_path = os.path.join(os.path.dirname(__file__), path)
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, val = line.split('=', 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
    except Exception as exc:
        print(f'Warning: could not load .env file: {exc}')


def _env(name, default=None):
    val = os.getenv(name, default)
    if isinstance(val, str):
        return val.strip().strip('"').strip("'")
    return val


_load_local_env_file()

app = Flask(__name__)
app.secret_key = _env('FLASK_SECRET_KEY', 'super-secret-key-for-arena')  # Needed for sessions
# Absolute path for the database to ensure consistency
base_dir = os.path.abspath(os.path.dirname(__file__))
if os.name == 'nt' and base_dir.startswith('\\?\\'):
    # SQLAlchemy/SQLite on Windows may fail with extended-length path prefix.
    base_dir = base_dir[4:]
db_path = os.path.join(base_dir, 'superheroes.db').replace('\\', '/')
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{db_path}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# Arena Matchmaking Queue: stores {queue_id: {"user_id", "hero_id", "bet", "timestamp", "opponent_user_id"}}
matchmaking_queue = {}
queue_lock = threading.Lock()
MATCHMAKING_WINDOW = 15  # seconds to wait for opponent
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,30}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 300
SESSION_IDLE_TIMEOUT_SECONDS = int(_env('SESSION_IDLE_TIMEOUT_SECONDS', '1800'))
SESSION_REMEMBER_TIMEOUT_SECONDS = int(_env('SESSION_REMEMBER_TIMEOUT_SECONDS', '1209600'))
PASSWORD_RESET_EXPIRY_MINUTES = int(_env('PASSWORD_RESET_EXPIRY_MINUTES', '30'))

_redis_client = None


def _get_redis_client():
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    if redis is None:
        return None
    host = _env('REDIS_HOST')
    port = _env('REDIS_PORT')
    username = _env('REDIS_USERNAME')
    password = _env('REDIS_PASSWORD')
    if not host or not port:
        return None
    try:
        _redis_client = redis.Redis(
            host=host,
            port=int(port),
            username=username,
            password=password,
            decode_responses=True,
        )
        _redis_client.ping()
        return _redis_client
    except Exception as exc:
        print(f"Redis unavailable, falling back to in-memory queue: {exc}")
        _redis_client = None
        return None


def _log_login_audit(username_attempt, success, reason, user_id=None):
    ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    user_agent = (request.user_agent.string or '')[:255]
    log = LoginAuditLog(
        user_id=user_id,
        username_attempt=username_attempt,
        ip_address=(ip or '')[:64],
        user_agent=user_agent,
        success=success,
        reason=(reason or '')[:255],
    )
    db.session.add(log)
    db.session.commit()


def _get_or_create_progress(user_id):
    progress = UserProgress.query.filter_by(user_id=user_id).first()
    if progress:
        return progress
    progress = UserProgress(user_id=user_id, season_id='S1', rank_points=0, rank_tier='Bronze')
    db.session.add(progress)
    db.session.commit()
    return progress


def _rank_from_points(points):
    if points >= 120:
        return 'Gold'
    if points >= 50:
        return 'Silver'
    return 'Bronze'


def _apply_rank_delta(user_id, delta):
    progress = _get_or_create_progress(user_id)
    before = progress.rank_points
    progress.rank_points = max(0, progress.rank_points + delta)
    progress.rank_tier = _rank_from_points(progress.rank_points)
    db.session.commit()
    return {
        'before_points': before,
        'after_points': progress.rank_points,
        'delta': progress.rank_points - before,
        'tier': progress.rank_tier,
    }


def _record_ledger(user_id, hero_id, event_type, amount, before, after, note=''):
    db.session.add(EconomyLedger(
        user_id=user_id,
        hero_id=hero_id,
        event_type=event_type,
        amount=amount,
        balance_before=before,
        balance_after=after,
        note=note[:255],
    ))


def _top_dna_factors(hero1, hero2):
    dna1 = calculate_combat_dna(hero1)
    dna2 = calculate_combat_dna(hero2)
    labels = {
        'intel': 'Intelligence',
        'str': 'Strength',
        'spd': 'Speed',
        'dur': 'Durability',
        'pwr': 'Power',
        'cbt': 'Combat',
    }
    diffs = []
    for key, label in labels.items():
        delta = dna1['dna_stats'][key] - dna2['dna_stats'][key]
        diffs.append((abs(delta), key, label, delta))
    diffs.sort(reverse=True)
    top = []
    for _, _, label, delta in diffs[:3]:
        if delta > 0:
            top.append(f"{label} advantage")
        else:
            top.append(f"{label} disadvantage")
    return top


def _record_security_event(user_id=None, hero_id=None, severity='low', category='anti_cheat', details=''):
    db.session.add(SecurityAuditLog(
        user_id=user_id,
        hero_id=hero_id,
        severity=severity,
        category=category,
        details=details[:255],
    ))


def _hash_token(raw_token):
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


def _send_password_reset_email(to_email, reset_token, username_hint=None):
    smtp_host = _env('SMTP_HOST')
    smtp_port = int(_env('SMTP_PORT', '587'))
    smtp_user = _env('SMTP_USER')
    smtp_password = _env('SMTP_PASSWORD')
    from_email = _env('SMTP_FROM_EMAIL', smtp_user or 'no-reply@localhost')

    if not smtp_host or not smtp_user or not smtp_password or not to_email:
        print(f"Password reset token (dev fallback): {reset_token}")
        return False

    app_base = _env('APP_BASE_URL', 'http://localhost:5000').rstrip('/')
    reset_link = f"{app_base}/arena/reset-password?token={reset_token}"
    if username_hint:
        reset_link = f"{reset_link}&identifier={username_hint}"

    message = EmailMessage()
    message['Subject'] = 'Arena Password Reset'
    message['From'] = from_email
    message['To'] = to_email
    message.set_content(
        "Use this password reset token to update your password:\n\n"
        f"Token: {reset_token}\n\n"
        f"Open reset page: {reset_link}\n\n"
        f"Token expires in {PASSWORD_RESET_EXPIRY_MINUTES} minutes."
    )

    with smtplib.SMTP(smtp_host, smtp_port) as smtp:
        smtp.starttls()
        smtp.login(smtp_user, smtp_password)
        smtp.send_message(message)
    return True



def _ensure_auth_schema():
    # Lightweight migration for existing DBs that were created before `users.email` existed.
    try:
        db.session.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(255)"))
        db.session.commit()
    except Exception:
        db.session.rollback()

    try:
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (email)"))
        db.session.commit()
    except Exception:
        db.session.rollback()
def _queue_state_eta_seconds():
    rc = _get_redis_client()
    if not rc:
        return MATCHMAKING_WINDOW
    values = rc.lrange('arena:queue:match_durations', 0, 19)
    if not values:
        return MATCHMAKING_WINDOW
    nums = [float(v) for v in values if str(v).replace('.', '', 1).isdigit()]
    if not nums:
        return MATCHMAKING_WINDOW
    return max(3, int(sum(nums) / len(nums)))




def _queue_entry_key(queue_id):
    return f"arena:queue:entry:{queue_id}"


def _queue_user_key(user_id):
    return f"arena:queue:user:{user_id}"


def _queue_put(queue_id, entry):
    rc = _get_redis_client()
    if rc:
        rc.setex(_queue_entry_key(queue_id), MATCHMAKING_WINDOW + 120, json.dumps(entry))
        rc.setex(_queue_user_key(entry['user_id']), MATCHMAKING_WINDOW + 120, queue_id)
        if entry.get('status') == 'waiting':
            rc.zadd('arena:queue:waiting', {queue_id: float(entry['timestamp'])})
        else:
            rc.zrem('arena:queue:waiting', queue_id)
        return
    with queue_lock:
        matchmaking_queue[queue_id] = entry


def _queue_get(queue_id):
    rc = _get_redis_client()
    if rc:
        raw = rc.get(_queue_entry_key(queue_id))
        return json.loads(raw) if raw else None
    with queue_lock:
        return matchmaking_queue.get(queue_id)


def _queue_delete(queue_id, user_id=None):
    rc = _get_redis_client()
    if rc:
        entry = _queue_get(queue_id)
        rc.delete(_queue_entry_key(queue_id))
        rc.zrem('arena:queue:waiting', queue_id)
        uid = user_id or (entry.get('user_id') if entry else None)
        if uid is not None:
            rc.delete(_queue_user_key(uid))
        return
    with queue_lock:
        if queue_id in matchmaking_queue:
            del matchmaking_queue[queue_id]


def _queue_get_by_user(user_id):
    rc = _get_redis_client()
    if rc:
        qid = rc.get(_queue_user_key(user_id))
        if not qid:
            return None, None
        return qid, _queue_get(qid)
    with queue_lock:
        for qid, entry in matchmaking_queue.items():
            if entry.get('user_id') == user_id:
                return qid, entry
    return None, None


def _queue_waiting_candidates(exclude_queue_id, exclude_user_id, now):
    rc = _get_redis_client()
    result = []
    if rc:
        min_ts = now - MATCHMAKING_WINDOW
        queue_ids = rc.zrangebyscore('arena:queue:waiting', min_ts, now)
        for qid in queue_ids:
            if qid == exclude_queue_id:
                continue
            entry = _queue_get(qid)
            if not entry:
                rc.zrem('arena:queue:waiting', qid)
                continue
            if entry.get('status') != 'waiting':
                rc.zrem('arena:queue:waiting', qid)
                continue
            if entry.get('user_id') == exclude_user_id:
                continue
            result.append((qid, entry))
        return result

    with queue_lock:
        for qid, entry in matchmaking_queue.items():
            if qid == exclude_queue_id:
                continue
            if entry.get('status') != 'waiting':
                continue
            if entry.get('user_id') == exclude_user_id:
                continue
            if (now - entry.get('timestamp', 0)) > MATCHMAKING_WINDOW:
                continue
            result.append((qid, entry))
    return result


def _queue_update(queue_id, entry):
    _queue_put(queue_id, entry)


def _queue_cleanup_stale(now=None):
    now = now or time.time()
    rc = _get_redis_client()
    if rc:
        cutoff = now - (MATCHMAKING_WINDOW + 5)
        stale_ids = rc.zrangebyscore('arena:queue:waiting', '-inf', cutoff)
        for qid in stale_ids:
            entry = _queue_get(qid)
            uid = entry.get('user_id') if entry else None
            _queue_delete(qid, uid)
        return

    with queue_lock:
        stale = [qid for qid, q in matchmaking_queue.items() if (now - q.get('timestamp', 0)) > (MATCHMAKING_WINDOW + 5)]
        for qid in stale:
            del matchmaking_queue[qid]

def _normalize_username(username):
    return (username or "").strip()


def _normalize_email(email):
    return (email or "").strip().lower()


def _validate_email(email):
    if not email:
        return "Email is required."
    if not EMAIL_PATTERN.match(email):
        return "Enter a valid email address."
    return None

def _validate_username(username):
    if not username:
        return "Username is required."
    if not USERNAME_PATTERN.match(username):
        return "Username must be 3-30 characters and use only letters, numbers, or underscores."
    return None

def _validate_password(password):
    if not password:
        return "Password is required."
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one number."
    return None


def _google_oauth_config():
    client_id = _env('GOOGLE_CLIENT_ID')
    client_secret = _env('GOOGLE_CLIENT_SECRET')
    redirect_uri = _env('GOOGLE_REDIRECT_URI')
    if not client_id or not client_secret or not redirect_uri:
        return None
    return {
        'client_id': client_id,
        'client_secret': client_secret,
        'redirect_uri': redirect_uri,
    }


def _safe_username_from_google(profile):
    email = (profile.get('email') or '').strip().lower()
    base = email.split('@')[0] if email else 'google_user'
    base = re.sub(r'[^a-zA-Z0-9_]', '_', base)[:20] or 'google_user'

    candidate = base
    suffix = 1
    while User.query.filter(db.func.lower(User.username) == candidate.lower()).first():
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate


def _get_or_create_user_from_google(profile):
    sub = profile.get('sub')
    email = _normalize_email(profile.get('email'))
    if not sub:
        return None, 'Missing Google subject identifier.'

    identity = OAuthIdentity.query.filter_by(provider='google', provider_user_id=sub).first()
    if identity:
        user = User.query.get(identity.user_id)
        if user:
            if email and not user.email:
                user.email = email
                db.session.commit()
            return user, None

    # If a password account already uses this email, link Google to that account.
    if email:
        existing_user = User.query.filter(db.func.lower(User.email) == email.lower()).first()
        if existing_user:
            db.session.add(OAuthIdentity(
                user_id=existing_user.id,
                provider='google',
                provider_user_id=sub,
                email=email,
            ))
            if not existing_user.email:
                existing_user.email = email
            db.session.commit()
            return existing_user, None

    username = _safe_username_from_google(profile)
    user = User(username=username, email=email, wallet_balance=200.0)
    user.set_password(secrets.token_urlsafe(32))

    if not User.query.first():
        user.is_admin = True

    db.session.add(user)
    db.session.flush()

    db.session.add(OAuthIdentity(
        user_id=user.id,
        provider='google',
        provider_user_id=sub,
        email=email,
    ))
    db.session.commit()

    _get_or_create_progress(user.id)
    return user, None



@app.before_request
def enforce_session_timeout():
    user_id = session.get('user_id')
    if not user_id:
        return

    now = int(time.time())
    last_seen = int(session.get('last_seen', now))
    remember_device = bool(session.get('remember_device', False))
    timeout = SESSION_REMEMBER_TIMEOUT_SECONDS if remember_device else SESSION_IDLE_TIMEOUT_SECONDS

    if now - last_seen > timeout:
        session.clear()
        return

    session['last_seen'] = now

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
    if not session.get('user_id'):
        return redirect(url_for('arena_login_page'))
    return render_template('arena.html')

@app.route('/arena/login')
def arena_login_page():
    if session.get('user_id'):
        return redirect(url_for('arena_page'))
    return render_template('arena_login.html')

@app.route('/arena/signup')
def arena_signup_page():
    if session.get('user_id'):
        return redirect(url_for('arena_page'))
    return render_template('arena_signup.html')

@app.route('/arena/forgot-password')
def arena_forgot_password_page():
    if session.get('user_id'):
        return redirect(url_for('arena_page'))
    return render_template('arena_forgot_password.html')

@app.route('/arena/reset-password')
def arena_reset_password_page():
    if session.get('user_id'):
        return redirect(url_for('arena_page'))
    return render_template('arena_reset_password.html')



def _google_oauth_start(flow='login'):
    cfg = _google_oauth_config()
    if not cfg:
        return redirect(url_for('arena_login_page'))

    state = secrets.token_urlsafe(24)
    session['google_oauth_state'] = state
    session['google_oauth_flow'] = flow
    session['google_oauth_next'] = url_for('arena_page')

    params = {
        'client_id': cfg['client_id'],
        'redirect_uri': cfg['redirect_uri'],
        'response_type': 'code',
        'scope': 'openid email profile',
        'state': state,
        'access_type': 'online',
    }
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
    return redirect(auth_url)


@app.route('/auth/google/login')
def google_login():
    return _google_oauth_start(flow='login')


@app.route('/auth/google/signup')
def google_signup():
    return _google_oauth_start(flow='signup')


@app.route('/auth/google/callback')
def google_callback():
    cfg = _google_oauth_config()
    if not cfg:
        return redirect(url_for('arena_login_page'))

    flow = session.pop('google_oauth_flow', 'login')
    post_auth_redirect = session.pop('google_oauth_next', url_for('arena_page'))
    failure_redirect = url_for('arena_signup_page') if flow == 'signup' else url_for('arena_login_page')

    error = request.args.get('error')
    if error:
        _log_login_audit(username_attempt='google', success=False, reason=f'google_error:{error}')
        return redirect(failure_redirect)

    state = request.args.get('state')
    expected_state = session.pop('google_oauth_state', None)
    if not state or state != expected_state:
        _log_login_audit(username_attempt='google', success=False, reason='google_state_mismatch')
        return redirect(failure_redirect)

    code = request.args.get('code')
    if not code:
        _log_login_audit(username_attempt='google', success=False, reason='google_missing_code')
        return redirect(failure_redirect)

    token_resp = requests.post(
        'https://oauth2.googleapis.com/token',
        data={
            'code': code,
            'client_id': cfg['client_id'],
            'client_secret': cfg['client_secret'],
            'redirect_uri': cfg['redirect_uri'],
            'grant_type': 'authorization_code',
        },
        timeout=15,
    )

    if token_resp.status_code != 200:
        _log_login_audit(username_attempt='google', success=False, reason='google_token_exchange_failed')
        return redirect(failure_redirect)

    token_json = token_resp.json()
    access_token = token_json.get('access_token')
    if not access_token:
        _log_login_audit(username_attempt='google', success=False, reason='google_no_access_token')
        return redirect(failure_redirect)

    profile_resp = requests.get(
        'https://openidconnect.googleapis.com/v1/userinfo',
        headers={'Authorization': f'Bearer {access_token}'},
        timeout=15,
    )

    if profile_resp.status_code != 200:
        _log_login_audit(username_attempt='google', success=False, reason='google_profile_fetch_failed')
        return redirect(failure_redirect)

    profile = profile_resp.json()
    user, err = _get_or_create_user_from_google(profile)
    if err or not user:
        _log_login_audit(username_attempt='google', success=False, reason='google_user_link_failed')
        return redirect(failure_redirect)

    progress = _get_or_create_progress(user.id)
    session.clear()
    session['user_id'] = user.id
    session['username'] = user.username
    session['remember_device'] = True
    session.permanent = True
    session['login_fail_count'] = 0
    session.pop('login_lock_until', None)
    session['last_seen'] = int(time.time())

    _log_login_audit(username_attempt=user.username, success=True, reason='google_login_success', user_id=user.id)

    return redirect(post_auth_redirect)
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
    data = request.get_json(silent=True) or {}
    username = _normalize_username(data.get('username'))
    email = _normalize_email(data.get('email'))
    password = data.get('password') or ''
    remember_device = bool(data.get('remember_device', False))

    username_error = _validate_username(username)
    if username_error:
        return jsonify({"success": False, "error": username_error}), 400

    email_error = _validate_email(email)
    if email_error:
        return jsonify({"success": False, "error": email_error}), 400

    password_error = _validate_password(password)
    if password_error:
        return jsonify({"success": False, "error": password_error}), 400

    existing_user = User.query.filter(db.func.lower(User.username) == username.lower()).first()
    if existing_user:
        return jsonify({"success": False, "error": "Username is already taken."}), 400

    existing_email = User.query.filter(db.func.lower(User.email) == email.lower()).first()
    if existing_email:
        return jsonify({"success": False, "error": "Email is already in use."}), 400

    new_user = User(username=username, email=email, wallet_balance=200.0)
    new_user.set_password(password)

    if not User.query.first():
        new_user.is_admin = True

    db.session.add(new_user)
    db.session.commit()

    _get_or_create_progress(new_user.id)

    session.clear()
    session['user_id'] = new_user.id
    session['username'] = new_user.username
    session['remember_device'] = remember_device
    session.permanent = remember_device
    session['login_fail_count'] = 0
    session.pop('login_lock_until', None)
    session['last_seen'] = int(time.time())

    _log_login_audit(username_attempt=username, success=True, reason='signup_auto_login', user_id=new_user.id)

    return jsonify({
        "success": True,
        "message": "Account created. You received $200 sign-in bonus.",
        "user": {**new_user.to_dict(), "rank": "Bronze", "rank_points": 0}
    })

@app.route('/api/arena/login', methods=['POST'])
def arena_login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get('identifier') or data.get('username') or data.get('email') or '').strip()
    password = data.get('password') or ''
    remember_device = bool(data.get('remember_device', False))

    now = time.time()
    lock_until = session.get('login_lock_until')
    if lock_until and now < lock_until:
        retry_in = int(lock_until - now)
        _log_login_audit(username_attempt=identifier, success=False, reason='session_rate_limited')
        return jsonify({
            "success": False,
            "error": f"Too many failed attempts. Try again in {retry_in}s."
        }), 429

    user = None
    if identifier:
        normalized = identifier.lower()
        user = User.query.filter((db.func.lower(User.username) == normalized) | (db.func.lower(User.email) == normalized)).first()

    if user and user.check_password(password):
        progress = _get_or_create_progress(user.id)
        session.clear()
        session['user_id'] = user.id
        session['username'] = user.username
        session['remember_device'] = remember_device
        session.permanent = remember_device
        session['login_fail_count'] = 0
        session.pop('login_lock_until', None)
        session['last_seen'] = int(time.time())
        _log_login_audit(username_attempt=identifier, success=True, reason='login_success', user_id=user.id)
        return jsonify({"success": True, "user": {**user.to_dict(), "rank": progress.rank_tier, "rank_points": progress.rank_points}})

    fail_count = int(session.get('login_fail_count', 0)) + 1
    session['login_fail_count'] = fail_count
    _log_login_audit(username_attempt=identifier, success=False, reason='invalid_credentials')

    if fail_count >= MAX_LOGIN_ATTEMPTS:
        session['login_lock_until'] = now + LOGIN_LOCKOUT_SECONDS
        session['login_fail_count'] = 0
        return jsonify({
            "success": False,
            "error": f"Too many failed attempts. Try again in {LOGIN_LOCKOUT_SECONDS}s."
        }), 429

    return jsonify({"success": False, "error": "Invalid username or password."}), 401


@app.route('/api/arena/forgot-password', methods=['POST'])
def arena_forgot_password():
    data = request.get_json(silent=True) or {}
    identifier = (data.get('identifier') or data.get('username') or data.get('email') or '').strip()

    if not identifier:
        return jsonify({"success": False, "error": "Username or email is required."}), 400

    normalized = identifier.lower()
    user = User.query.filter(
        (db.func.lower(User.username) == normalized) |
        (db.func.lower(User.email) == normalized)
    ).first()

    # Always return generic message to avoid account enumeration.
    generic_message = "If that account exists, a reset token has been sent."
    if not user:
        return jsonify({"success": True, "message": generic_message})

    if not user.email:
        return jsonify({"success": True, "message": generic_message})

    raw_token = secrets.token_urlsafe(24)
    token_hash = _hash_token(raw_token)
    expires_at = datetime.utcnow() + timedelta(minutes=PASSWORD_RESET_EXPIRY_MINUTES)

    db.session.add(PasswordResetToken(user_id=user.id, token_hash=token_hash, expires_at=expires_at, used=False))
    db.session.commit()

    try:
        _send_password_reset_email(user.email, raw_token, user.username)
    except Exception as exc:
        print(f"Password reset email error: {exc}")

    return jsonify({"success": True, "message": generic_message})


@app.route('/api/arena/reset-password', methods=['POST'])
def arena_reset_password():
    data = request.get_json(silent=True) or {}
    identifier = (data.get('identifier') or data.get('username') or data.get('email') or '').strip()
    token = (data.get('token') or '').strip()
    new_password = data.get('new_password') or ''

    password_error = _validate_password(new_password)
    if password_error:
        return jsonify({"success": False, "error": password_error}), 400

    if not identifier or not token:
        return jsonify({"success": False, "error": "Username/email and reset token are required."}), 400

    normalized = identifier.lower()
    user = User.query.filter(
        (db.func.lower(User.username) == normalized) |
        (db.func.lower(User.email) == normalized)
    ).first()
    if not user:
        return jsonify({"success": False, "error": "Invalid reset request."}), 400

    hashed = _hash_token(token)
    token_row = PasswordResetToken.query.filter_by(user_id=user.id, token_hash=hashed, used=False).order_by(PasswordResetToken.id.desc()).first()
    if not token_row or token_row.expires_at < datetime.utcnow():
        return jsonify({"success": False, "error": "Invalid or expired token."}), 400

    user.set_password(new_password)
    token_row.used = True
    db.session.commit()

    _log_login_audit(username_attempt=user.username, success=True, reason='password_reset', user_id=user.id)

    return jsonify({"success": True, "message": "Password has been reset. You can now log in."})


@app.route('/api/arena/me')
def arena_me():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"error": "Not logged in"}), 401
    user = User.query.get(user_id)
    if not user:
        session.clear()
        return jsonify({"error": "Not logged in"}), 401
    progress = _get_or_create_progress(user.id)
    return jsonify({**user.to_dict(), "rank": progress.rank_tier, "rank_points": progress.rank_points})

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
    """
    Legacy single-call matchmaking (used by tooling/tests).
    The interactive UI uses the new polling-based endpoints below.
    This implementation still performs the original blocking wait.
    """
    global matchmaking_queue

    user_id = session.get('user_id')
    if not user_id: 
        return jsonify({"error": "Unauthorized"}), 401
    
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

    current_time = time.time()
    queue_id = str(uuid.uuid4())
    
    # Add current player to queue immediately
    with queue_lock:
        matchmaking_queue[queue_id] = {
            "user_id": user_id,
            "hero_id": my_hero_id,
            "bet": bet,
            "timestamp": current_time
        }
    
    # Wait full matchmaking window for opponent
    time.sleep(MATCHMAKING_WINDOW)
    
    opponent = None
    opponent_user = None
    
    # After waiting, check for any available opponents
    current_time_final = time.time()
    with queue_lock:
        # Find other players in queue within window
        waiting_queues = [
            (qid, q) for qid, q in matchmaking_queue.items()
            if q['user_id'] != user_id and  # Different account
               (current_time_final - q['timestamp']) <= MATCHMAKING_WINDOW
        ]
        
        if waiting_queues:
            # Match with random waiting player
            match_queue_id, matched_queue = random.choice(waiting_queues)
            opponent = ArenaHero.query.get(matched_queue['hero_id'])
            opponent_user = User.query.get(matched_queue['user_id'])
            
            # Remove both from queue
            del matchmaking_queue[queue_id]
            del matchmaking_queue[match_queue_id]
        else:
            # No player match, remove self from queue
            if queue_id in matchmaking_queue:
                del matchmaking_queue[queue_id]
    
    # If no player opponent found, use a boss
    if not opponent:
        bosses = ArenaHero.query.filter_by(is_boss=True).all()
        if not bosses:
            return jsonify({"error": "Arena is empty. No opponents or Admin Bosses available!"}), 500
        opponent = random.choice(bosses)
    
    # Conduct single fight
    result = simulate_arena_fight(my_hero, opponent, bet)
    
    # Update hero stats
    my_hero.battles_fought += 1
    opponent.battles_fought += 1
    
    # Update Wallets and Experience
    reward = result['reward']
    if result['winner_id'] == my_hero.id:
        user.wallet_balance += reward
        my_hero.battles_won += 1
        my_hero.experience += 5
        opponent.experience = max(0, (opponent.experience or 0) - 5)
        if opponent_user:
            opponent_user.wallet_balance -= reward
    else:
        user.wallet_balance -= reward
        opponent.battles_won += 1
        opponent.experience += 5
        my_hero.experience = max(0, (my_hero.experience or 0) - 5)
        if opponent_user:
            opponent_user.wallet_balance += reward
        
    # Auto-update prices if listed on market
    if my_hero.price > 0:
        my_hero.price = calculate_hero_price_by_experience(my_hero.experience)
    if opponent.price > 0:
        opponent.price = calculate_hero_price_by_experience(opponent.experience)
    
    # Record battle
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
            "my_score": result["score1"],
            "opponent_score": result["score2"],
            "opponent_username": opponent_user.username if opponent_user else "AI Boss",
        "is_vs_boss": opponent.is_boss,
        "matched_with": "player" if opponent_user else "boss"
    })


@app.route('/api/arena/matchmake/start', methods=['POST'])
def arena_matchmake_start():
    """
    Step 1: place current user into queue.
    Supports safe rejoin if a waiting queue already exists for this user.
    """
    _queue_cleanup_stale()

    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    my_hero_id = data.get('hero_id')
    bet = float(data.get('bet', 10.0))

    if bet < 1.0 or bet > 15.0:
        return jsonify({"success": False, "error": "Bet must be between 1 and 15 USD"}), 400

    user = User.query.get(user_id)
    if not user or user.wallet_balance < bet:
        return jsonify({"success": False, "error": "Insufficient funds"}), 400

    my_hero = ArenaHero.query.get(my_hero_id)
    if not my_hero or my_hero.owner_id != user_id:
        return jsonify({"success": False, "error": "Invalid hero"}), 400

    existing_qid, existing_entry = _queue_get_by_user(user_id)
    if existing_qid and existing_entry and existing_entry.get('status') == 'waiting':
        return jsonify({
            "success": True,
            "queue_id": existing_qid,
            "queue_state": "searching",
            "estimated_wait_seconds": _queue_state_eta_seconds(),
            "fallback_in_seconds": max(0, int(MATCHMAKING_WINDOW - (time.time() - existing_entry.get('timestamp', time.time())))),
            "rejoined": True,
        })

    queue_id = str(uuid.uuid4())
    now = time.time()
    entry = {
        "user_id": user_id,
        "hero_id": my_hero_id,
        "bet": bet,
        "timestamp": now,
        "status": "waiting",
        "result_payload": None,
    }
    _queue_put(queue_id, entry)

    return jsonify({
        "success": True,
        "queue_id": queue_id,
        "queue_state": "searching",
        "estimated_wait_seconds": _queue_state_eta_seconds(),
        "fallback_in_seconds": MATCHMAKING_WINDOW,
        "rejoined": False,
    })


@app.route('/api/arena/matchmake/cancel/<queue_id>', methods=['POST'])
def arena_matchmake_cancel(queue_id):
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    entry = _queue_get(queue_id)
    if not entry:
        return jsonify({"success": False, "error": "Matchmaking session not found"}), 404

    if entry.get('user_id') != user_id:
        return jsonify({"success": False, "error": "Forbidden"}), 403

    if entry.get('status') == 'done':
        return jsonify({"success": False, "error": "Match already resolved"}), 400

    _queue_delete(queue_id, user_id)
    return jsonify({"success": True, "message": "Queue cancelled"})


def _resolve_battle_payload(my_hero, opponent, user, opponent_user, bet):
    replay_seed = hashlib.sha256(f"{my_hero.id}:{opponent.id}:{bet}:{int(time.time())}".encode()).hexdigest()[:16]
    result = simulate_arena_fight(my_hero, opponent, bet, replay_seed=replay_seed)

    before_user_balance = user.wallet_balance
    before_opp_balance = opponent_user.wallet_balance if opponent_user else None

    my_hero.battles_fought += 1
    opponent.battles_fought += 1

    reward = result["reward"]
    if result["winner_id"] == my_hero.id:
        user.wallet_balance += reward
        my_hero.battles_won += 1
        my_hero.experience += 5
        opponent.experience = max(0, (opponent.experience or 0) - 5)
        my_xp_delta = 5
        opp_xp_delta = -5
        my_rank_delta = 4
        opp_rank_delta = -2
        if opponent_user:
            opponent_user.wallet_balance -= reward
    else:
        user.wallet_balance -= reward
        opponent.battles_won += 1
        opponent.experience += 5
        my_hero.experience = max(0, (my_hero.experience or 0) - 5)
        my_xp_delta = -5
        opp_xp_delta = 5
        my_rank_delta = -2
        opp_rank_delta = 4
        if opponent_user:
            opponent_user.wallet_balance += reward

    if my_hero.price > 0:
        my_hero.price = calculate_hero_price_by_experience(my_hero.experience)
    if opponent.price > 0:
        opponent.price = calculate_hero_price_by_experience(opponent.experience)

    db.session.add(ArenaBattleRecord(
        hero1_id=my_hero.id,
        hero2_id=opponent.id,
        winner_id=result["winner_id"],
        bet_amount=bet,
    ))

    my_rank = _apply_rank_delta(user.id, my_rank_delta)
    opp_rank = _apply_rank_delta(opponent_user.id, opp_rank_delta) if opponent_user else {"delta": 0, "tier": "Boss"}

    _record_ledger(user.id, my_hero.id, 'battle_win' if result['winner_id'] == my_hero.id else 'battle_loss', (reward if result['winner_id'] == my_hero.id else -reward), before_user_balance, user.wallet_balance, note=f"vs {opponent.name}")
    if opponent_user:
        _record_ledger(opponent_user.id, opponent.id, 'battle_win' if result['winner_id'] == opponent.id else 'battle_loss', (reward if result['winner_id'] == opponent.id else -reward), before_opp_balance, opponent_user.wallet_balance, note=f"vs {my_hero.name}")

    # Anti-cheat signal example: impossible stat profile.
    if sum([my_hero.intelligence, my_hero.strength, my_hero.speed, my_hero.durability, my_hero.power, my_hero.combat]) >= 595:
        _record_security_event(user_id=user.id, hero_id=my_hero.id, severity='medium', details='Hero has near-maxed stats; manual review suggested')

    if sum([opponent.intelligence, opponent.strength, opponent.speed, opponent.durability, opponent.power, opponent.combat]) >= 595 and opponent_user:
        _record_security_event(user_id=opponent_user.id, hero_id=opponent.id, severity='medium', details='Hero has near-maxed stats; manual review suggested')

    db.session.commit()

    factors_my = _top_dna_factors(my_hero, opponent)
    factors_opp = _top_dna_factors(opponent, my_hero)

    payload_me = {
        "success": True,
        "queue_state": "ready",
        "result": result,
        "new_balance": user.wallet_balance,
        "my_hero": my_hero.to_dict(),
        "opponent": opponent.to_dict(),
        "my_score": result["score1"],
        "opponent_score": result["score2"],
        "opponent_username": opponent_user.username if opponent_user else "AI Boss",
        "is_vs_boss": opponent.is_boss,
        "matched_with": "player" if opponent_user else "boss",
        "battle_insights": factors_my,
        "deltas": {
            "wallet": round(user.wallet_balance - before_user_balance, 2),
            "xp": my_xp_delta,
            "rank": my_rank.get('delta', 0),
        },
        "rank": {
            "tier": my_rank.get('tier', 'Bronze'),
            "points": my_rank.get('after_points', 0),
        }
    }

    payload_opp = {
        "success": True,
        "queue_state": "ready",
        "result": result,
        "new_balance": opponent_user.wallet_balance if opponent_user else 0,
        "my_hero": opponent.to_dict(),
        "opponent": my_hero.to_dict(),
        "my_score": result["score2"],
        "opponent_score": result["score1"],
        "opponent_username": user.username,
        "is_vs_boss": False,
        "matched_with": "player",
        "battle_insights": factors_opp,
        "deltas": {
            "wallet": round((opponent_user.wallet_balance - before_opp_balance) if opponent_user else 0, 2),
            "xp": opp_xp_delta,
            "rank": opp_rank.get('delta', 0),
        },
        "rank": {
            "tier": opp_rank.get('tier', 'Bronze'),
            "points": opp_rank.get('after_points', 0),
        }
    }

    return payload_me, payload_opp


@app.route('/api/arena/matchmake/status/<queue_id>')
def arena_matchmake_status(queue_id):
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    now = time.time()
    _queue_cleanup_stale(now)

    entry = _queue_get(queue_id)
    if not entry:
        return jsonify({"success": False, "error": "Matchmaking session not found or expired"}), 404

    if entry.get("user_id") != user_id:
        return jsonify({"success": False, "error": "Forbidden"}), 403

    if entry.get("status") == "done" and entry.get("result_payload") is not None:
        return jsonify(entry["result_payload"])

    elapsed = now - entry.get("timestamp", now)
    fallback_in = max(0, int(MATCHMAKING_WINDOW - elapsed))

    candidates = _queue_waiting_candidates(queue_id, user_id, now)
    if candidates:
        candidates.sort(key=lambda item: item[0])
        opponent_queue_id, opponent_entry = candidates[0]
        leader_id = min(queue_id, opponent_queue_id)

        if queue_id != leader_id:
            return jsonify({
                "success": False,
                "status": "waiting",
                "queue_state": "found_player",
                "estimated_wait_seconds": _queue_state_eta_seconds(),
                "fallback_in_seconds": fallback_in,
            })

        my_hero = ArenaHero.query.get(entry["hero_id"])
        opp_hero = ArenaHero.query.get(opponent_entry["hero_id"])
        user = User.query.get(entry["user_id"])
        opp_user = User.query.get(opponent_entry["user_id"])
        bet = entry["bet"]

        payload_me, payload_opp = _resolve_battle_payload(my_hero, opp_hero, user, opp_user, bet)

        entry["status"] = "done"
        entry["result_payload"] = payload_me
        opponent_entry["status"] = "done"
        opponent_entry["result_payload"] = payload_opp

        _queue_update(queue_id, entry)
        _queue_update(opponent_queue_id, opponent_entry)

        rc = _get_redis_client()
        if rc:
            rc.lpush('arena:queue:match_durations', str(int(elapsed)))
            rc.ltrim('arena:queue:match_durations', 0, 99)

        return jsonify(payload_me)

    if elapsed < MATCHMAKING_WINDOW:
        return jsonify({
            "success": False,
            "status": "waiting",
            "queue_state": "searching",
            "estimated_wait_seconds": _queue_state_eta_seconds(),
            "fallback_in_seconds": fallback_in,
        })

    bosses = ArenaHero.query.filter_by(is_boss=True).all()
    if not bosses:
        return jsonify({"success": False, "error": "Arena is empty. No opponents or Admin Bosses available!"}), 500

    my_hero = ArenaHero.query.get(entry["hero_id"])
    user = User.query.get(entry["user_id"])
    bet = entry["bet"]
    opponent = random.choice(bosses)

    payload, _ = _resolve_battle_payload(my_hero, opponent, user, None, bet)
    payload["matched_with"] = "boss"
    payload["queue_state"] = "ready"

    entry["status"] = "done"
    entry["result_payload"] = payload
    _queue_update(queue_id, entry)

    rc = _get_redis_client()
    if rc:
        rc.lpush('arena:queue:match_durations', str(int(elapsed)))
        rc.ltrim('arena:queue:match_durations', 0, 99)

    return jsonify(payload)


@app.route('/api/arena/queue-health')
def arena_queue_health():
    now = time.time()
    waiting = len(_queue_waiting_candidates(None, None, now))
    return jsonify({
        "waiting_players": waiting,
        "estimated_wait_seconds": _queue_state_eta_seconds(),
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
    """Put a hero up for sale with automatic pricing based on experience"""
    user_id = session.get('user_id')
    if not user_id: return jsonify({"error": "Unauthorized"}), 401
    
    hero = ArenaHero.query.get(hero_id)
    if not hero or hero.owner_id != user_id or hero.is_boss:
        return jsonify({"error": "Cannot sell this hero"}), 403
    
    # Calculate price automatically based on experience
    price = calculate_hero_price_by_experience(hero.experience)
    hero.price = price
    _record_ledger(user_id, hero.id, 'sell_listed', 0.0, User.query.get(user_id).wallet_balance, User.query.get(user_id).wallet_balance, note=f'Listed at ${price:.2f}')
    db.session.commit()
    return jsonify({"success": True, "message": f"Hero listed for sale at ${price:.2f}"})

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
    price_paid = hero.price
    user_before = user.wallet_balance
    seller_before = seller.wallet_balance
    user.wallet_balance -= price_paid
    seller.wallet_balance += price_paid
    hero.owner_id = user_id
    hero.price = 0  # Remove from market

    _record_ledger(user.id, hero.id, 'buy_hero', -price_paid, user_before, user.wallet_balance, note=f'Bought from {seller.username}')
    _record_ledger(seller.id, hero.id, 'sell_hero', price_paid, seller_before, seller.wallet_balance, note=f'Sold to {user.username}')
    db.session.commit()
    return jsonify({"success": True, "message": f"Purchased {hero.name} for ${price_paid:.2f}"})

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
    
    # Check if player already hired this mercenary template
    # Check both by mercenary_template field (new heroes) and by name (old heroes without the field)
    existing = ArenaHero.query.filter_by(owner_id=user_id, is_boss=False).all()
    for hero in existing:
        # Check if already recruited by template field (new heroes)
        if hero.mercenary_template == template_name:
            return jsonify({"error": f"You have already recruited {template_name}. Each mercenary is a unique individual."}), 400
        # Check legacy heroes without mercenary_template field that match the guild template name
        if hero.mercenary_template is None and hero.name == template_name:
            return jsonify({"error": f"You have already recruited {template_name}. Each mercenary is a unique individual."}), 400
    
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
        is_boss=False,
        mercenary_template=template_name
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

    top_heroes = ArenaHero.query.filter_by(is_boss=False).order_by(ArenaHero.experience.desc()).limit(10).all()
    top_players = User.query.filter_by(is_admin=False).order_by(User.wallet_balance.desc()).limit(10).all()
    top_ranked = UserProgress.query.order_by(UserProgress.rank_points.desc()).limit(10).all()

    ranked_payload = []
    for p_row in top_ranked:
        u = User.query.get(p_row.user_id)
        if u:
            ranked_payload.append({
                "username": u.username,
                "rank_tier": p_row.rank_tier,
                "rank_points": p_row.rank_points,
            })

    return jsonify({
        "total_battles": total_battles,
        "total_users": total_users,
        "total_heroes": total_heroes,
        "queue_estimated_wait_seconds": _queue_state_eta_seconds(),
        "top_heroes": [
            {"name": h.name, "experience": h.experience, "battles_won": h.battles_won}
            for h in top_heroes
        ],
        "top_players": [
            {"username": p.username, "wallet_balance": p.wallet_balance}
            for p in top_players
        ],
        "top_ranked": ranked_payload,
    })

@app.route('/api/arena/profile/<username>')
def arena_profile(username):
    user = User.query.filter(db.func.lower(User.username) == username.lower()).first()
    if not user:
        return jsonify({"error": "User not found"}), 404

    progress = _get_or_create_progress(user.id)
    heroes = ArenaHero.query.filter_by(owner_id=user.id, is_boss=False).all()
    hero_ids = [h.id for h in heroes]
    recent = []
    if hero_ids:
        recent = ArenaBattleRecord.query.filter((ArenaBattleRecord.hero1_id.in_(hero_ids)) | (ArenaBattleRecord.hero2_id.in_(hero_ids))).order_by(ArenaBattleRecord.timestamp.desc()).limit(20).all()

    return jsonify({
        "username": user.username,
        "wallet_balance": user.wallet_balance,
        "rank_tier": progress.rank_tier,
        "rank_points": progress.rank_points,
        "heroes": [h.to_dict() for h in heroes],
        "recent_battles": [
            {
                "id": r.id,
                "hero1_id": r.hero1_id,
                "hero2_id": r.hero2_id,
                "winner_id": r.winner_id,
                "bet_amount": r.bet_amount,
                "timestamp": r.timestamp.isoformat(),
            }
            for r in recent
        ]
    })


@app.route('/api/arena/ledger')
def arena_ledger():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    rows = EconomyLedger.query.filter_by(user_id=user_id).order_by(EconomyLedger.created_at.desc()).limit(50).all()
    return jsonify([
        {
            "id": r.id,
            "event_type": r.event_type,
            "amount": r.amount,
            "balance_before": r.balance_before,
            "balance_after": r.balance_after,
            "note": r.note,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ])


@app.route('/api/arena/battle-history/<int:hero_id>')
def arena_battle_history(hero_id):
    records = ArenaBattleRecord.query.filter((ArenaBattleRecord.hero1_id == hero_id) | (ArenaBattleRecord.hero2_id == hero_id)).order_by(ArenaBattleRecord.timestamp.desc()).limit(25).all()
    return jsonify([
        {
            "id": r.id,
            "hero1_id": r.hero1_id,
            "hero2_id": r.hero2_id,
            "winner_id": r.winner_id,
            "bet_amount": r.bet_amount,
            "timestamp": r.timestamp.isoformat(),
        }
        for r in records
    ])


@app.route('/api/admin/security-audit')
def admin_security_audit():
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user or not user.is_admin:
        return jsonify({"error": "Unauthorized"}), 403

    rows = SecurityAuditLog.query.order_by(SecurityAuditLog.created_at.desc()).limit(100).all()
    return jsonify([
        {
            "id": r.id,
            "user_id": r.user_id,
            "hero_id": r.hero_id,
            "severity": r.severity,
            "category": r.category,
            "details": r.details,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ])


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

with app.app_context():
    db.create_all()
    _ensure_auth_schema()

if __name__ == '__main__':
    app.run(debug=True, port=5000)






















