# SQLite to MySQL Migration (One-Time)

## 1) Set MySQL env vars in `.env`
Use your Aiven/MySQL credentials:

- `DB_HOST`
- `DB_PORT`
- `DB_USER`
- `DB_PASSWORD`
- `DB_NAME`

## 2) Install dependencies
```powershell
pip install -r requirements.txt
```

## 3) Ensure MySQL schema exists
Start the app once so tables are created in MySQL:
```powershell
python app.py
```
Then stop it.

## 4) Run migration
```powershell
python migrate_sqlite_to_mysql.py --sqlite-path superheroes.db
```

By default, target tables are cleared first (`truncate`) to avoid duplicates.

## 5) Optional safer dry-style run
Keep existing target rows (no truncate):
```powershell
python migrate_sqlite_to_mysql.py --sqlite-path superheroes.db --no-truncate
```

## 6) Verify
Run app and check login/users/heroes/store transactions:
```powershell
python app.py
```

## Notes
- Script requires target URI to resolve to MySQL (`mysql+pymysql://...`).
- If script reports missing tables, run `python app.py` once against MySQL and retry.
