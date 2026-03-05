import argparse
import os
import secrets
from datetime import datetime
from urllib.parse import quote_plus

from sqlalchemy import MetaData, create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.sql.sqltypes import Boolean, DateTime, Float, Integer, Numeric, String, Text
from werkzeug.security import generate_password_hash


def load_local_env(path='.env'):
    if not os.path.exists(path):
        return
    with open(path, 'r', encoding='utf-8') as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, val = line.split('=', 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


def mysql_uri_from_env() -> str:
    host = (os.getenv('DB_HOST') or '').strip()
    port = (os.getenv('DB_PORT') or '3306').strip()
    user = (os.getenv('DB_USER') or '').strip()
    password = os.getenv('DB_PASSWORD') or ''
    name = (os.getenv('DB_NAME') or '').strip()

    if host and user and name:
        return (
            f"mysql+pymysql://{quote_plus(user)}:{quote_plus(password)}"
            f"@{host}:{port}/{name}?charset=utf8mb4"
        )

    explicit = (os.getenv('DATABASE_URL') or '').strip()
    if explicit:
        if explicit.startswith('mysql://'):
            return explicit.replace('mysql://', 'mysql+pymysql://', 1)
        return explicit

    raise RuntimeError('Missing MySQL config. Set DB_HOST/DB_USER/DB_PASSWORD/DB_NAME (or DATABASE_URL).')


def reflect_metadata(engine: Engine) -> MetaData:
    meta = MetaData()
    meta.reflect(bind=engine)
    return meta


def chunked_rows(result, batch_size: int):
    batch = []
    for row in result:
        batch.append(dict(row._mapping))
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def ensure_missing_tables(source_meta: MetaData, target_engine: Engine):
    target_meta = reflect_metadata(target_engine)
    target_table_names = set(target_meta.tables.keys())
    missing_names = [t.name for t in source_meta.sorted_tables if t.name not in target_table_names and t.name != 'alembic_version']
    if not missing_names:
        return

    print(f"Creating {len(missing_names)} missing table(s) in MySQL...")
    clone_meta = MetaData()
    for src_table in source_meta.sorted_tables:
        if src_table.name == 'alembic_version':
            continue
        src_table.to_metadata(clone_meta)

    with target_engine.begin() as conn:
        conn.execute(text('SET FOREIGN_KEY_CHECKS=0'))
        clone_meta.create_all(bind=conn, checkfirst=True)
        conn.execute(text('SET FOREIGN_KEY_CHECKS=1'))


def _fallback_by_type(col_type):
    if isinstance(col_type, (String, Text)):
        return ''
    if isinstance(col_type, (Integer, Numeric, Float)):
        return 0
    if isinstance(col_type, Boolean):
        return False
    if isinstance(col_type, DateTime):
        return datetime.utcnow()
    return ''


def _legacy_password_hash(row):
    # Deterministic enough for migration runtime, secure enough to force reset/login flow.
    seed = f"legacy:{row.get('id', 'u')}:{secrets.token_urlsafe(12)}"
    return generate_password_hash(seed)


def _users_row_hardening(row, dst_cols):
    uid = row.get('id', 'x')

    if 'username' in dst_cols:
        username = (row.get('username') or '').strip()
        if not username:
            row['username'] = f'legacy_user_{uid}'

    if 'email' in dst_cols:
        email = (row.get('email') or '').strip()
        if not email:
            row['email'] = f'legacy_user_{uid}@local.invalid'

    # Bridge schemas where one side has password, the other password_hash.
    if 'password_hash' in dst_cols and (not row.get('password_hash')):
        if row.get('password'):
            row['password_hash'] = row.get('password')
        else:
            row['password_hash'] = _legacy_password_hash(row)

    if 'password' in dst_cols and (not row.get('password')):
        if row.get('password_hash'):
            row['password'] = row.get('password_hash')
        else:
            row['password'] = _legacy_password_hash(row)

    if 'wallet_balance' in dst_cols and row.get('wallet_balance') is None:
        row['wallet_balance'] = 200.0

    return row


def normalize_row_for_target(table_name, row, dst_table):
    dst_cols = {c.name: c for c in dst_table.columns}
    out = {}

    for key, val in row.items():
        if key in dst_cols:
            out[key] = val

    # Known-table hardening first.
    if table_name == 'users':
        out = _users_row_hardening(out, dst_cols)

    # Fill required non-null target columns if missing/null.
    for col_name, col in dst_cols.items():
        if col.nullable:
            continue
        if col_name not in out or out[col_name] is None:
            if col.default is not None or col.server_default is not None:
                continue
            out[col_name] = _fallback_by_type(col.type)

    return out


def row_count(conn, table):
    return conn.execute(select(text('count(*)')).select_from(table)).scalar() or 0


def migrate(sqlite_path: str, target_uri: str, truncate_first: bool, batch_size: int):
    sqlite_abs = os.path.abspath(sqlite_path)
    if not os.path.exists(sqlite_abs):
        raise FileNotFoundError(f'SQLite file not found: {sqlite_abs}')

    sqlite_norm = sqlite_abs.replace('\\', '/')
    source_uri = f"sqlite:///{sqlite_norm}"
    source_engine = create_engine(source_uri)
    target_engine = create_engine(target_uri)

    source_meta = reflect_metadata(source_engine)
    ensure_missing_tables(source_meta, target_engine)
    target_meta = reflect_metadata(target_engine)

    source_tables = [t for t in source_meta.sorted_tables if t.name != 'alembic_version']

    print(f"Source: {source_uri}")
    print(f"Target: {target_uri.split('@')[-1]}")
    print(f"Tables to migrate: {len(source_tables)}")

    with target_engine.begin() as dst_conn:
        dst_conn.execute(text('SET FOREIGN_KEY_CHECKS=0'))

        if truncate_first:
            for src_table in reversed(source_tables):
                dst_table = target_meta.tables.get(src_table.name)
                if dst_table is not None:
                    dst_conn.execute(dst_table.delete())
            print('Target tables truncated.')

        for src_table in source_tables:
            dst_table = target_meta.tables.get(src_table.name)
            if dst_table is None:
                print(f"- {src_table.name}: skipped (missing on target)")
                continue

            copied = 0
            with source_engine.connect() as src_conn:
                result = src_conn.execute(select(src_table))
                for batch in chunked_rows(result, batch_size=batch_size):
                    norm_batch = [normalize_row_for_target(src_table.name, r, dst_table) for r in batch]
                    dst_conn.execute(dst_table.insert(), norm_batch)
                    copied += len(norm_batch)

            print(f"- {src_table.name}: {copied} rows")

        dst_conn.execute(text('SET FOREIGN_KEY_CHECKS=1'))

    print('Migration complete. Running row-count verification...')

    mismatches = []
    with source_engine.connect() as src_conn, target_engine.connect() as dst_conn:
        for src_table in source_tables:
            dst_table = target_meta.tables.get(src_table.name)
            if dst_table is None:
                mismatches.append((src_table.name, 'missing', 'missing'))
                continue
            src_n = row_count(src_conn, src_table)
            dst_n = row_count(dst_conn, dst_table)
            status = 'OK' if src_n == dst_n else 'MISMATCH'
            print(f"  {src_table.name}: sqlite={src_n} mysql={dst_n} [{status}]")
            if src_n != dst_n:
                mismatches.append((src_table.name, src_n, dst_n))

    if mismatches:
        raise RuntimeError(f'Count verification failed for tables: {mismatches}')

    print('Verification passed: all table row counts match.')


def main():
    load_local_env('.env')

    parser = argparse.ArgumentParser(description='One-time SQLite to MySQL migration for SuperHeroBattle')
    parser.add_argument('--sqlite-path', default='superheroes.db', help='Path to source sqlite file')
    parser.add_argument('--target-uri', default='', help='Optional explicit target MySQL SQLAlchemy URI')
    parser.add_argument('--no-truncate', action='store_true', help='Do not clear target tables before insert')
    parser.add_argument('--batch-size', type=int, default=500, help='Insert batch size')
    args = parser.parse_args()

    target_uri = (args.target_uri or '').strip() or mysql_uri_from_env()
    if not target_uri.startswith('mysql+pymysql://'):
        raise RuntimeError('Target URI must be mysql+pymysql://...')

    migrate(
        sqlite_path=args.sqlite_path,
        target_uri=target_uri,
        truncate_first=not args.no_truncate,
        batch_size=max(1, args.batch_size),
    )


if __name__ == '__main__':
    main()
