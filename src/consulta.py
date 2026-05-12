"""
Interfaz interactiva para consultar barca_db.duckdb
====================================================
Uso:
  python consulta.py                       -> modo interactivo (escribe SQL)
  python consulta.py "SELECT * FROM games LIMIT 5"  -> ejecuta una query y sale
  python consulta.py tablas                -> lista todas las tablas con sus columnas

Atajos rapidos (escribe sin comillas):
  tablas           -> muestra esquema completo de la BD
  partidos         -> ultimos 20 partidos
  masia            -> canteranos con apariciones en el dataset
  goleadores       -> top 15 goleadores del Barca
  temporada 2018   -> resumen de la temporada 2018/2019
  jugador messi    -> busca jugador por nombre
  partido 2015-05-17  -> busca partidos por fecha
  exportar         -> exporta el ultimo resultado a CSV

Comandos:
  salir / exit / q -> cerrar
  help / ayuda     -> mostrar esta ayuda
"""

import sys
import os
import duckdb
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "barca_db.duckdb")
BARCA_ID = 131
EXPORT_DIR = os.path.join(ROOT, "exports")

# ── Shortcuts ─────────────────────────────────────────────────
SHORTCUTS = {
    "tablas": """
        SELECT t.table_name,
               STRING_AGG(c.column_name || ' (' || c.data_type || ')', ', '
                          ORDER BY c.ordinal_position) AS columnas,
               (SELECT COUNT(*) FROM information_schema.columns c2
                WHERE c2.table_name = t.table_name) AS n_cols
        FROM information_schema.tables t
        JOIN information_schema.columns c ON c.table_name = t.table_name
        WHERE t.table_schema = 'main'
        GROUP BY t.table_name
        ORDER BY t.table_name
    """,

    "partidos": f"""
        SELECT g.date, g.home_club_name, g.home_club_goals,
               g.away_club_goals, g.away_club_name,
               g.competition_id, g.season
        FROM games g
        ORDER BY g.date DESC
        LIMIT 20
    """,

    "masia": f"""
        SELECT mp.player_name, mp.birth_year,
               COUNT(DISTINCT a.game_id) AS partidos,
               SUM(a.goals) AS goles,
               SUM(a.assists) AS asistencias,
               SUM(a.minutes_played) AS minutos
        FROM masia_players mp
        JOIN appearances a ON a.player_id = mp.player_id
        WHERE a.player_club_id = {BARCA_ID}
        GROUP BY mp.player_name, mp.birth_year
        ORDER BY partidos DESC
    """,

    "goleadores": f"""
        SELECT p.name, SUM(a.goals) AS goles,
               SUM(a.assists) AS asistencias,
               COUNT(DISTINCT a.game_id) AS partidos,
               SUM(a.minutes_played) AS minutos,
               ROUND(SUM(a.goals)*90.0/NULLIF(SUM(a.minutes_played),0), 2) AS goles_p90
        FROM appearances a
        JOIN players p USING (player_id)
        WHERE a.player_club_id = {BARCA_ID}
        GROUP BY p.name
        HAVING SUM(a.goals) > 0
        ORDER BY goles DESC
        LIMIT 15
    """,
}


def get_shortcut(text):
    """Check if text matches a shortcut or dynamic pattern."""
    lower = text.strip().lower()

    # Direct shortcuts
    if lower in SHORTCUTS:
        return SHORTCUTS[lower]

    # temporada XXXX
    if lower.startswith("temporada"):
        parts = lower.split()
        if len(parts) >= 2:
            year = parts[1]
            return f"""
                SELECT g.date, g.home_club_name, g.home_club_goals,
                       g.away_club_goals, g.away_club_name,
                       g.competition_id,
                       CASE WHEN (g.home_club_id={BARCA_ID} AND g.home_club_goals > g.away_club_goals)
                              OR (g.away_club_id={BARCA_ID} AND g.away_club_goals > g.home_club_goals)
                            THEN 'V'
                            WHEN g.home_club_goals = g.away_club_goals THEN 'E'
                            ELSE 'D' END AS resultado
                FROM games g
                WHERE g.season = {year}
                ORDER BY g.date
            """

    # jugador NOMBRE
    if lower.startswith("jugador"):
        name = text.strip()[len("jugador"):].strip()
        return f"""
            SELECT p.player_id, p.name, p.date_of_birth, p.position,
                   p.country_of_citizenship,
                   COUNT(DISTINCT a.game_id) AS partidos,
                   SUM(a.goals) AS goles, SUM(a.assists) AS asistencias,
                   SUM(a.minutes_played) AS minutos,
                   CASE WHEN mp.player_id IS NOT NULL THEN 'SI' ELSE 'NO' END AS canterano
            FROM players p
            LEFT JOIN appearances a ON a.player_id = p.player_id AND a.player_club_id = {BARCA_ID}
            LEFT JOIN masia_players mp ON mp.player_id = p.player_id
            WHERE p.name ILIKE '%{name}%'
            GROUP BY p.player_id, p.name, p.date_of_birth, p.position,
                     p.country_of_citizenship, canterano
            ORDER BY partidos DESC
        """

    # partido FECHA
    if lower.startswith("partido"):
        fecha = text.strip()[len("partido"):].strip()
        return f"""
            SELECT g.date, g.home_club_name, g.home_club_goals,
                   g.away_club_goals, g.away_club_name, g.competition_id,
                   g.stadium, g.attendance
            FROM games g
            WHERE CAST(g.date AS VARCHAR) LIKE '%{fecha}%'
            ORDER BY g.date
        """

    return None


def print_table(columns, rows):
    """Pretty-print query results as aligned table."""
    if not rows:
        print("  (sin resultados)")
        return

    # Convert all values to strings
    str_rows = []
    for row in rows:
        str_rows.append([str(v) if v is not None else "NULL" for v in row])

    # Calculate column widths
    widths = [len(c) for c in columns]
    for row in str_rows:
        for i, val in enumerate(row):
            widths[i] = min(max(widths[i], len(val)), 45)  # cap at 45

    # Print header
    header = "  ".join(c.ljust(widths[i]) for i, c in enumerate(columns))
    print(f"  {header}")
    print(f"  {'  '.join('-' * w for w in widths)}")

    # Print rows
    for row in str_rows:
        line = "  ".join(val[:45].ljust(widths[i]) for i, val in enumerate(row))
        print(f"  {line}")

    print(f"\n  ({len(rows)} filas)")


def run_query(con, sql):
    """Execute SQL and return (columns, rows)."""
    result = con.execute(sql)
    columns = [desc[0] for desc in result.description]
    rows = result.fetchall()
    return columns, rows


def export_csv(columns, rows, name=None):
    """Export last result to CSV."""
    os.makedirs(EXPORT_DIR, exist_ok=True)
    if not name:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        name = f"consulta_{ts}.csv"
    path = os.path.join(EXPORT_DIR, name)
    import csv
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columns)
        w.writerows(rows)
    print(f"  Exportado: {path} ({len(rows)} filas)")


HELP_TEXT = __doc__


def main():
    # Single query mode
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        con = duckdb.connect(DB_PATH, read_only=True)
        shortcut = get_shortcut(query)
        sql = shortcut if shortcut else query
        try:
            cols, rows = run_query(con, sql)
            print_table(cols, rows)
        except Exception as e:
            print(f"  Error: {e}")
        con.close()
        return

    # Interactive mode
    print("""
  ====================================================
    FC Barcelona DB - Consulta interactiva
    Escribe SQL o un atajo (tablas, masia, goleadores...)
    Escribe 'ayuda' para ver todos los atajos
  ====================================================
    """)

    con = duckdb.connect(DB_PATH, read_only=True)
    last_result = (None, None)

    while True:
        try:
            text = input("\n  barca_db> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Adios!")
            break

        if not text:
            continue

        lower = text.lower()

        if lower in ("salir", "exit", "q", "quit"):
            print("  Adios!")
            break

        if lower in ("help", "ayuda", "?"):
            print(HELP_TEXT)
            continue

        if lower == "exportar":
            if last_result[0]:
                export_csv(*last_result)
            else:
                print("  No hay resultado previo para exportar.")
            continue

        # Check shortcuts first, then raw SQL
        shortcut = get_shortcut(text)
        sql = shortcut if shortcut else text

        try:
            cols, rows = run_query(con, sql)
            last_result = (cols, rows)
            print_table(cols, rows)
        except Exception as e:
            print(f"  Error: {e}")
            print("  Escribe 'ayuda' para ver los atajos disponibles.")

    con.close()


if __name__ == "__main__":
    main()
