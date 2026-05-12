"""
EDA: FC Barcelona Dataset (2012-2023)
Incluye limpieza de masia_players (born <= 1965)
"""

import os
import duckdb

ROOT     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH  = os.path.join(ROOT, "barca_db.duckdb")
BARCA_ID = 131

con = duckdb.connect(DB_PATH)

def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

def tabla(rows, headers=None):
    if not rows:
        print("  (sin datos)")
        return
    if headers:
        print("  " + "  ".join(f"{h}" for h in headers))
        print("  " + "-" * 55)
    for r in rows:
        print("  " + "  ".join(str(v) for v in r))

# =============================================================
section("1. SCOPE DEL DATASET")
# =============================================================

row = con.execute("""
    SELECT COUNT(*)    AS total_partidos,
           MIN(date)   AS primer_partido,
           MAX(date)   AS ultimo_partido,
           MIN(season) AS primera_temporada,
           MAX(season) AS ultima_temporada
    FROM games
""").fetchone()

print(f"""
  Total partidos    : {row[0]}
  Primer partido    : {row[1]}
  Ultimo partido    : {row[2]}
  Primera temporada : {row[3]}/{row[3]+1}
  Ultima temporada  : {row[4]}/{row[4]+1}
""")

# Primer y ultimo partido con detalle
first = con.execute("""
    SELECT date, home_club_name, away_club_name,
           home_club_goals, away_club_goals, competition_id
    FROM games ORDER BY date ASC LIMIT 1
""").fetchone()
last = con.execute("""
    SELECT date, home_club_name, away_club_name,
           home_club_goals, away_club_goals, competition_id
    FROM games ORDER BY date DESC LIMIT 1
""").fetchone()

print(f"  Primer partido: {first[0]}  {first[1]} {first[3]}-{first[4]} {first[2]}  [{first[5]}]")
print(f"  Ultimo partido: {last[0]}  {last[1]}  {last[3]}-{last[4]}  {last[2]}  [{last[5]}]")

# =============================================================
section("2. PARTIDOS POR COMPETICION Y TEMPORADA")
# =============================================================

print("\n  Por competicion:")
rows = con.execute("""
    SELECT c.name, COUNT(*) AS n,
           MIN(g.date)::VARCHAR AS desde,
           MAX(g.date)::VARCHAR AS hasta
    FROM games g JOIN competitions c USING (competition_id)
    GROUP BY c.name ORDER BY n DESC
""").fetchall()
for r in rows:
    print(f"  {r[0]:<40} {r[1]:>4} partidos  ({r[2]} -> {r[3]})")

print("\n  Por temporada:")
rows = con.execute("""
    SELECT season,
           COUNT(*) AS partidos,
           SUM(CASE WHEN (home_club_id=131 AND home_club_goals > away_club_goals)
                      OR (away_club_id=131 AND away_club_goals > home_club_goals)
               THEN 1 ELSE 0 END) AS victorias,
           SUM(CASE WHEN home_club_goals = away_club_goals THEN 1 ELSE 0 END) AS empates,
           SUM(CASE WHEN (home_club_id=131 AND home_club_goals < away_club_goals)
                      OR (away_club_id=131 AND away_club_goals < home_club_goals)
               THEN 1 ELSE 0 END) AS derrotas,
           SUM(CASE WHEN home_club_id=131 THEN home_club_goals ELSE away_club_goals END) AS gf,
           SUM(CASE WHEN home_club_id=131 THEN away_club_goals ELSE home_club_goals END) AS gc
    FROM games
    GROUP BY season ORDER BY season
""").fetchall()
print(f"  {'Temp':<8} {'Part':>4}  {'V':>3} {'E':>3} {'D':>3}  {'GF':>4} {'GC':>4}")
print("  " + "-"*40)
for r in rows:
    print(f"  {r[0]}/{r[0]+1}  {r[1]:>4}  {r[2]:>3} {r[3]:>3} {r[4]:>3}  {r[5]:>4} {r[6]:>4}")

# =============================================================
section("3. BALANCE GLOBAL DEL BARCA")
# =============================================================

row = con.execute(f"""
    SELECT
        COUNT(*)                                               AS total,
        SUM(CASE WHEN is_win=1 THEN 1 ELSE 0 END)             AS victorias,
        SUM(CASE WHEN is_win=0 AND own_goals=opponent_goals
                 THEN 1 ELSE 0 END)                            AS empates,
        SUM(CASE WHEN is_win=0 AND own_goals<opponent_goals
                 THEN 1 ELSE 0 END)                            AS derrotas,
        SUM(own_goals)                                         AS gf,
        SUM(opponent_goals)                                    AS gc,
        ROUND(SUM(own_goals)*1.0/COUNT(*),2)                   AS gpj
    FROM club_games WHERE club_id = {BARCA_ID}
""").fetchone()
print(f"""
  Total  : {row[0]}
  V/E/D  : {row[1]} / {row[2]} / {row[3]}
  GF/GC  : {row[4]} / {row[5]}  (media {row[6]} goles/partido)
  % win  : {round(row[1]/row[0]*100,1)}%
""")

# Local vs Visitante
rows = con.execute(f"""
    SELECT hosting,
           COUNT(*)                                        AS partidos,
           SUM(CASE WHEN is_win=1 THEN 1 ELSE 0 END)      AS victorias,
           ROUND(AVG(own_goals),2)                         AS media_gf,
           ROUND(AVG(opponent_goals),2)                    AS media_gc
    FROM club_games WHERE club_id={BARCA_ID}
    GROUP BY hosting ORDER BY hosting
""").fetchall()
print(f"  {'Condicion':<8} {'Part':>5}  {'V':>4}  {'GF/P':>6}  {'GC/P':>6}")
print("  " + "-"*40)
for r in rows:
    cond = "Local" if r[0]=='Home' else "Visitante"
    print(f"  {cond:<9} {r[1]:>5}  {r[2]:>4}  {r[3]:>6}  {r[4]:>6}")

# =============================================================
section("4. GOLES: TOP GOLEADORES Y ASISTENTES")
# =============================================================

print("\n  Top 10 goleadores jugando para el Barca:")
rows = con.execute(f"""
    SELECT p.name, SUM(a.goals) AS goles,
           COUNT(DISTINCT a.game_id) AS partidos,
           ROUND(SUM(a.goals)*1.0/COUNT(DISTINCT a.game_id),2) AS gpj
    FROM appearances a JOIN players p USING (player_id)
    WHERE a.player_club_id = {BARCA_ID} AND a.goals > 0
    GROUP BY p.name ORDER BY goles DESC LIMIT 10
""").fetchall()
print(f"  {'Jugador':<28} {'Goles':>6}  {'Partidos':>8}  {'G/P':>5}")
print("  " + "-"*52)
for r in rows:
    print(f"  {r[0]:<28} {r[1]:>6}  {r[2]:>8}  {r[3]:>5}")

print("\n  Top 10 asistentes jugando para el Barca:")
rows = con.execute(f"""
    SELECT p.name, SUM(a.assists) AS asistencias,
           COUNT(DISTINCT a.game_id) AS partidos
    FROM appearances a JOIN players p USING (player_id)
    WHERE a.player_club_id = {BARCA_ID} AND a.assists > 0
    GROUP BY p.name ORDER BY asistencias DESC LIMIT 10
""").fetchall()
print(f"  {'Jugador':<28} {'Asist':>6}  {'Partidos':>8}")
print("  " + "-"*45)
for r in rows:
    print(f"  {r[0]:<28} {r[1]:>6}  {r[2]:>8}")

# =============================================================
section("5. MINUTOS JUGADOS Y SUSTITUCIONES")
# =============================================================

row = con.execute(f"""
    SELECT COUNT(DISTINCT game_id)           AS partidos_con_datos,
           SUM(minutes_played)               AS total_minutos,
           ROUND(AVG(minutes_played),1)      AS media_min_por_aparicion,
           COUNT(*)                          AS total_apariciones
    FROM appearances WHERE player_club_id = {BARCA_ID}
""").fetchone()
print(f"""
  Apariciones de jugadores del Barca : {row[3]}
  Total minutos registrados          : {row[1]:,}
  Media minutos por aparicion        : {row[2]}
""")

# Sustituciones por partido
row = con.execute(f"""
    SELECT ROUND(COUNT(*)*1.0/COUNT(DISTINCT game_id),2) AS subs_por_partido,
           COUNT(*) AS total_subs
    FROM game_events
    WHERE type='Substitutions' AND club_id={BARCA_ID}
""").fetchone()
print(f"  Total sustituciones del Barca  : {row[1]}")
print(f"  Media sustituciones/partido    : {row[0]}")

# Minutos mas frecuentes de sustitucion
print("\n  Minutos mas frecuentes de sustitucion (top 10):")
rows = con.execute(f"""
    SELECT minute, COUNT(*) AS n
    FROM game_events
    WHERE type='Substitutions' AND club_id={BARCA_ID}
    GROUP BY minute ORDER BY n DESC LIMIT 10
""").fetchall()
print("  " + "  ".join(f"min {r[0]}:{r[1]}" for r in rows))

# =============================================================
section("6. RIVALES MAS FRECUENTES")
# =============================================================

rows = con.execute(f"""
    SELECT COALESCE(cl.name, 'Desconocido') AS rival,
           COUNT(*)                                         AS partidos,
           SUM(CASE WHEN cg.is_win=1 THEN 1 ELSE 0 END)    AS victorias,
           SUM(CASE WHEN cg.is_win=0 AND cg.own_goals=cg.opponent_goals
                    THEN 1 ELSE 0 END)                      AS empates,
           SUM(CASE WHEN cg.is_win=0 AND cg.own_goals<cg.opponent_goals
                    THEN 1 ELSE 0 END)                      AS derrotas
    FROM club_games cg
    LEFT JOIN clubs cl ON cl.club_id = cg.opponent_id
    WHERE cg.club_id = {BARCA_ID}
    GROUP BY rival ORDER BY partidos DESC LIMIT 15
""").fetchall()
print(f"\n  {'Rival':<32} {'P':>4}  {'V':>4}  {'E':>4}  {'D':>4}")
print("  " + "-"*52)
for r in rows:
    print(f"  {r[0]:<32} {r[1]:>4}  {r[2]:>4}  {r[3]:>4}  {r[4]:>4}")

# =============================================================
section("7. TARJETAS")
# =============================================================

row = con.execute(f"""
    SELECT SUM(yellow_cards) AS amarillas,
           SUM(red_cards)    AS rojas,
           ROUND(SUM(yellow_cards)*1.0/COUNT(DISTINCT game_id),2) AS am_p_partido
    FROM appearances WHERE player_club_id={BARCA_ID}
""").fetchone()
print(f"""
  Tarjetas amarillas : {row[0]}  ({row[2]}/partido)
  Tarjetas rojas     : {row[1]}
""")

print("  Jugadores con mas tarjetas amarillas (Barca):")
rows = con.execute(f"""
    SELECT p.name, SUM(a.yellow_cards) AS amarillas, SUM(a.red_cards) AS rojas
    FROM appearances a JOIN players p USING (player_id)
    WHERE a.player_club_id={BARCA_ID}
    GROUP BY p.name HAVING amarillas > 0
    ORDER BY amarillas DESC LIMIT 8
""").fetchall()
for r in rows:
    print(f"  {r[0]:<28}  {r[1]:>3} amarillas  {r[2]:>2} rojas")

# =============================================================
section("8. LA MASIA - LIMPIEZA Y ESTADISTICAS")
# =============================================================

# Antes de limpiar
total_antes = con.execute("SELECT COUNT(*) FROM masia_players").fetchone()[0]
print(f"\n  Total antes de limpieza : {total_antes}")

# Asegurar columna birth_year (puede no existir si fue creada sin ella)
cols = [r[1] for r in con.execute("PRAGMA table_info(masia_players)").fetchall()]
csv_path = os.path.join(ROOT, "data", "raw", "masia_players_raw.csv").replace("\\", "/")
if 'birth_year' not in cols:
    con.execute("ALTER TABLE masia_players ADD COLUMN birth_year INTEGER")
    con.execute(f"""
        UPDATE masia_players AS m
        SET birth_year = TRY_CAST(c.birth_year AS INTEGER)
        FROM read_csv_auto('{csv_path}') AS c
        WHERE m.player_id = TRY_CAST(c.player_id AS INTEGER)
    """)
    print("  Columna birth_year anadida desde CSV.")

# Eliminar jugadores nacidos en 1965 o antes (o sin año conocido)
eliminados = con.execute("""
    SELECT COUNT(*) FROM masia_players
    WHERE birth_year <= 1965 OR birth_year IS NULL
""").fetchone()[0]

con.execute("""
    DELETE FROM masia_players
    WHERE birth_year <= 1965 OR birth_year IS NULL
""")

total_despues = con.execute("SELECT COUNT(*) FROM masia_players").fetchone()[0]
print(f"  Eliminados (born<=1965) : {eliminados}")
print(f"  Total tras limpieza     : {total_despues}")

# Distribucion por decada de nacimiento
print("\n  Distribucion por decada de nacimiento:")
rows = con.execute("""
    SELECT (CAST(birth_year AS INTEGER) / 10) * 10 AS decada,
           COUNT(*) AS jugadores
    FROM masia_players
    GROUP BY decada ORDER BY decada
""").fetchall()
for r in rows:
    bar = '#' * (r[1] // 2)
    print(f"  {r[0]}s  {r[1]:>4}  {bar}")

# Cuantos tienen apariciones en nuestro dataset (solo jugando para el Barca)
matched = con.execute(f"""
    SELECT COUNT(DISTINCT mp.player_id)
    FROM masia_players mp
    JOIN appearances a ON a.player_id = mp.player_id
    WHERE a.player_club_id = {BARCA_ID}
""").fetchone()[0]
print(f"\n  Masia players con apariciones para el Barca (2012-23): {matched}")

# Los 20 con mas partidos en el dataset
print("\n  Top 20 masia players por partidos con el Barca (2012-23):")
rows = con.execute(f"""
    SELECT mp.player_name,
           CAST(mp.birth_year AS INTEGER)          AS born,
           COUNT(DISTINCT a.game_id)               AS partidos,
           SUM(a.goals)                            AS goles,
           SUM(a.minutes_played)                   AS minutos
    FROM masia_players mp
    JOIN appearances a ON a.player_id = mp.player_id
    WHERE a.player_club_id = {BARCA_ID}
    GROUP BY mp.player_name, born
    ORDER BY partidos DESC LIMIT 20
""").fetchall()
print(f"  {'Jugador':<28} {'Nac':>5}  {'Part':>5}  {'Goles':>6}  {'Min':>7}")
print("  " + "-"*56)
for r in rows:
    print(f"  {r[0]:<28} {r[1]:>5}  {r[2]:>5}  {r[3]:>6}  {r[4]:>7}")

# =============================================================
section("9. COBERTURA MASIA POR PARTIDO (preview)")
# =============================================================

# Para cada partido: cuantos masia players tuvo el Barca en campo
rows = con.execute(f"""
    SELECT g.date,
           g.home_club_name || ' vs ' || g.away_club_name AS partido,
           COUNT(DISTINCT a.player_id)                    AS masia_players_en_acta
    FROM games g
    JOIN appearances a ON a.game_id = g.game_id
    JOIN masia_players mp ON mp.player_id = a.player_id
    WHERE a.player_club_id = {BARCA_ID}
    GROUP BY g.game_id, g.date, partido
    ORDER BY masia_players_en_acta ASC
    LIMIT 10
""").fetchall()
print("\n  Partidos con MENOS masia players en el acta:")
print(f"  {'Fecha':<12} {'Partido':<45} {'Masia':>5}")
print("  " + "-"*64)
for r in rows:
    partido = r[1] if r[1] else "N/A"
    print(f"  {str(r[0]):<12} {partido:<45} {r[2]:>5}")

row = con.execute(f"""
    SELECT ROUND(AVG(cnt),2) AS media
    FROM (
        SELECT g.game_id, COUNT(DISTINCT a.player_id) AS cnt
        FROM games g
        JOIN appearances a ON a.game_id = g.game_id
        JOIN masia_players mp ON mp.player_id = a.player_id
        WHERE a.player_club_id = {BARCA_ID}
        GROUP BY g.game_id
    )
""").fetchone()
print(f"\n  Media de masia players por partido en el acta: {row[0]}")

# =============================================================
section("RESUMEN TABLAS BD")
# =============================================================
tables = con.execute("""
    SELECT table_name FROM information_schema.tables
    WHERE table_schema='main' ORDER BY table_name
""").fetchall()
print()
for (t,) in tables:
    n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"  {t:<28} {n:>8,} filas")

con.close()
print("\nEDA completo.")
