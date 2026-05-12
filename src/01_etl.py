"""
ETL: FC Barcelona Database
Fuente: Transfermarkt dataset (archive/)
Filtro: partidos del FC Barcelona desde el año 2000
Motor: DuckDB 1.5+
"""

import duckdb
import os
import sys

# -------------------------------------------------------------
# CONFIG
# -------------------------------------------------------------
ROOT     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH  = os.path.join(ROOT, "barca_db.duckdb")
ARCHIVE  = os.path.join(ROOT, "data", "raw").replace("\\", "/")
MIN_DATE = "2000-01-01"

# -------------------------------------------------------------
# HELPERS
# -------------------------------------------------------------
def csv(name: str) -> str:
    return f"read_csv_auto('{ARCHIVE}/{name}.csv', null_padding=true)"

def section(title: str):
    print(f"\n{'='*60}\n  {title}\n{'='*60}")

def step(n: int, total: int, msg: str):
    print(f"  [{n}/{total}] {msg}", end=" ... ", flush=True)

def ok(n: int):
    print(f"{n:,} filas")

# -------------------------------------------------------------
# INIT
# -------------------------------------------------------------
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
    print(f"!  Borrada BD anterior: {DB_PATH}")

con = duckdb.connect(DB_PATH)

# -------------------------------------------------------------
# 0. IDENTIFICAR CLUB_ID DEL FC BARCELONA
# -------------------------------------------------------------
section("PASO 0 - Identificar FC Barcelona")
candidates = con.execute(f"""
    SELECT club_id, name, domestic_competition_id
    FROM {csv('clubs')}
    WHERE name ILIKE '%barcelona%'
    ORDER BY club_id
""").fetchall()

print("  Clubs con 'barcelona' en el nombre:")
for row in candidates:
    print(f"    club_id={row[0]}  name={row[1]}  liga={row[2]}")

# FC Barcelona en Transfermarkt = club_id 131, liga española ES1
BARCA_ID = 131
print(f"\n  -> Usando BARCA_ID = {BARCA_ID} (FC Barcelona, ES1)")

# -------------------------------------------------------------
# 1. GAMES - partidos del Barça desde 2000
# -------------------------------------------------------------
section("PASO 1 - Partidos")
step(1, 8, "Creando tabla games")
con.execute(f"""
    CREATE TABLE games AS
    SELECT *
    FROM {csv('games')}
    WHERE (home_club_id = {BARCA_ID} OR away_club_id = {BARCA_ID})
      AND CAST(date AS DATE) >= '{MIN_DATE}'
    ORDER BY date
""")
n = con.execute("SELECT COUNT(*) FROM games").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 2. COMPETITIONS - solo las que jugó el Barça
# -------------------------------------------------------------
step(2, 8, "Creando tabla competitions")
con.execute(f"""
    CREATE TABLE competitions AS
    SELECT DISTINCT c.*
    FROM {csv('competitions')} c
    INNER JOIN games g ON g.competition_id = c.competition_id
""")
n = con.execute("SELECT COUNT(*) FROM competitions").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 3. CLUBS - Barça + todos los rivales
# -------------------------------------------------------------
step(3, 8, "Creando tabla clubs")
con.execute(f"""
    CREATE TABLE clubs AS
    SELECT club_id, club_code, name, domestic_competition_id,
           stadium_name, stadium_seats, last_season, url
    FROM {csv('clubs')}
    WHERE club_id IN (
        SELECT home_club_id FROM games
        UNION
        SELECT away_club_id FROM games
    )
""")
n = con.execute("SELECT COUNT(*) FROM clubs").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 4. CLUB_GAMES - registros por equipo en cada partido
# -------------------------------------------------------------
step(4, 8, "Creando tabla club_games")
con.execute(f"""
    CREATE TABLE club_games AS
    SELECT cg.*
    FROM {csv('club_games')} cg
    INNER JOIN games g ON g.game_id = cg.game_id
""")
n = con.execute("SELECT COUNT(*) FROM club_games").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 5. APPEARANCES - apariciones en partidos del Barça
# -------------------------------------------------------------
step(5, 8, "Creando tabla appearances")
con.execute(f"""
    CREATE TABLE appearances AS
    SELECT a.*
    FROM {csv('appearances')} a
    INNER JOIN games g ON g.game_id = a.game_id
""")
n = con.execute("SELECT COUNT(*) FROM appearances").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 6. PLAYERS - jugadores que aparecen en esos partidos
# -------------------------------------------------------------
step(6, 8, "Creando tabla players")
con.execute(f"""
    CREATE TABLE players AS
    SELECT player_id, first_name, last_name, name,
           date_of_birth, country_of_birth, city_of_birth,
           country_of_citizenship, sub_position, position,
           foot, height_in_cm,
           market_value_in_eur, highest_market_value_in_eur,
           url
    FROM {csv('players')}
    WHERE player_id IN (
        SELECT DISTINCT player_id FROM appearances
    )
""")
n = con.execute("SELECT COUNT(*) FROM players").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 7. GAME_EVENTS - eventos en partidos del Barça
#    (sustituciones, goles, tarjetas - clave para análisis por minuto)
# -------------------------------------------------------------
step(7, 8, "Creando tabla game_events")
con.execute(f"""
    CREATE TABLE game_events AS
    SELECT ROW_NUMBER() OVER () AS event_id, ge.*
    FROM {csv('game_events')} ge
    INNER JOIN games g ON g.game_id = ge.game_id
""")
n = con.execute("SELECT COUNT(*) FROM game_events").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 8. PLAYER_VALUATIONS - valoraciones de mercado (solo jugadores Barça)
# -------------------------------------------------------------
step(8, 8, "Creando tabla player_valuations")
con.execute(f"""
    CREATE TABLE player_valuations AS
    SELECT pv.*
    FROM {csv('player_valuations')} pv
    WHERE pv.player_id IN (SELECT player_id FROM players)
      AND pv.current_club_id = {BARCA_ID}
""")
n = con.execute("SELECT COUNT(*) FROM player_valuations").fetchone()[0]
ok(n)

# -------------------------------------------------------------
# 9. MASIA_PLAYERS - tabla auxiliar (pendiente de poblar)
# -------------------------------------------------------------
con.execute("""
    CREATE TABLE masia_players (
        player_id         INTEGER PRIMARY KEY,
        player_name       VARCHAR NOT NULL,
        approx_debut_year INTEGER,
        source            VARCHAR
    )
""")
print(f"\n  [+] Tabla masia_players creada (vacía, pendiente de poblar)")

# -------------------------------------------------------------
# EXPLORACIÓN BÁSICA
# -------------------------------------------------------------
section("EXPLORACIÓN BÁSICA")

# --- Rango temporal y total de partidos ---
row = con.execute("""
    SELECT COUNT(*)              AS total,
           MIN(date)             AS primer_partido,
           MAX(date)             AS ultimo_partido
    FROM games
""").fetchone()
print(f"\n  Partidos totales : {row[0]:,}")
print(f"  Primer partido   : {row[1]}")
print(f"  Último partido   : {row[2]}")

# --- Partidos por competición ---
print("\n  Partidos por competición:")
rows = con.execute("""
    SELECT c.name, COUNT(*) AS n,
           MIN(g.date) AS desde, MAX(g.date) AS hasta
    FROM games g
    JOIN competitions c USING (competition_id)
    GROUP BY c.name
    ORDER BY n DESC
""").fetchall()
for r in rows:
    print(f"    {r[0]:<38}  {r[1]:>4} partidos  ({r[2]} -> {r[3]})")

# --- Balance del Barça ---
print("\n  Balance del FC Barcelona:")
row = con.execute(f"""
    SELECT
        SUM(CASE WHEN is_win = 1 THEN 1 ELSE 0 END)                          AS victorias,
        SUM(CASE WHEN is_win = 0 AND own_goals =  opponent_goals THEN 1 ELSE 0 END) AS empates,
        SUM(CASE WHEN is_win = 0 AND own_goals <  opponent_goals THEN 1 ELSE 0 END) AS derrotas,
        SUM(own_goals)      AS goles_favor,
        SUM(opponent_goals) AS goles_contra
    FROM club_games
    WHERE club_id = {BARCA_ID}
""").fetchone()
print(f"    V {row[0]}  E {row[1]}  D {row[2]}   "
      f"GF {row[3]}  GC {row[4]}")

# --- Top 10 goleadores (jugando para el Barça) ---
print("\n  Top 10 goleadores del Barça (en este dataset):")
rows = con.execute(f"""
    SELECT p.name,
           SUM(a.goals)            AS goles,
           COUNT(DISTINCT a.game_id) AS partidos
    FROM appearances a
    JOIN players p USING (player_id)
    WHERE a.player_club_id = {BARCA_ID}
      AND a.goals > 0
    GROUP BY p.name
    ORDER BY goles DESC
    LIMIT 10
""").fetchall()
for i, r in enumerate(rows, 1):
    print(f"    {i:>2}. {r[0]:<28}  {r[1]:>3} goles en {r[2]} partidos")

# --- Tipos de eventos en juegos del Barça ---
print("\n  Tipos de eventos registrados:")
rows = con.execute("""
    SELECT type, COUNT(*) AS n
    FROM game_events
    GROUP BY type
    ORDER BY n DESC
""").fetchall()
for r in rows:
    print(f"    {r[0]:<20}  {r[1]:,}")

# --- Jugadores con más sustituciones (entradas) en el Barça ---
print("\n  Top 10 jugadores con más entradas como suplente (Barça):")
rows = con.execute(f"""
    SELECT p.name, COUNT(*) AS entradas
    FROM game_events ge
    JOIN players p ON p.player_id = ge.player_in_id
    JOIN games g ON g.game_id = ge.game_id
    WHERE ge.type = 'Substitutions'
      AND ge.club_id = {BARCA_ID}
    GROUP BY p.name
    ORDER BY entradas DESC
    LIMIT 10
""").fetchall()
for i, r in enumerate(rows, 1):
    print(f"    {i:>2}. {r[0]:<28}  {r[1]:>3} entradas")

# -------------------------------------------------------------
section("RESUMEN FINAL")
tables = con.execute("""
    SELECT table_name,
           (SELECT COUNT(*) FROM information_schema.columns
            WHERE table_name = t.table_name) AS columnas
    FROM information_schema.tables t
    WHERE table_schema = 'main'
    ORDER BY table_name
""").fetchall()

print(f"  Base de datos: {DB_PATH}")
print(f"  Tablas creadas:")
for t in tables:
    n = con.execute(f"SELECT COUNT(*) FROM {t[0]}").fetchone()[0]
    print(f"    {t[0]:<25}  {n:>8,} filas  ({t[1]} columnas)")

con.close()
print(f"\n  OK Listo. Abre '{DB_PATH}' con DuckDB CLI o cualquier cliente SQL.\n")
