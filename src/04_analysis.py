"""
ANALYSIS: La Masia en cada minuto - FC Barcelona (2012-2023)
=============================================================
Experimento principal:
  Fue verdad que el Barca siempre tuvo al menos 1 canterano en campo?

Preguntas adicionales:
  - Correlacion entre % canteranos y resultado (V/E/D)
  - Evolucion temporal de la presencia de La Masia
  - Minutos jugados por canteranos vs fichajes por temporada
  - Impacto por competicion
  - El "pipeline" juvenil: debuts y rampas de minutos

Output:  graficas en output/ + CSVs de resultados
"""

import os
import duckdb
import pandas as pd
import matplotlib
matplotlib.use('Agg')  # non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns

# ── Config ────────────────────────────────────────────────────
ROOT     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH  = os.path.join(ROOT, "barca_db.duckdb")
BARCA_ID = 131
OUT_DIR  = os.path.join(ROOT, "output")
os.makedirs(OUT_DIR, exist_ok=True)

sns.set_theme(style="whitegrid", palette="muted", font_scale=1.1)
BARCA_BLUE = "#004D98"
BARCA_RED  = "#A50044"
BARCA_GOLD = "#EDBB00"

con = duckdb.connect(DB_PATH, read_only=True)

def save(fig, name):
    path = os.path.join(OUT_DIR, name)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  -> {path}")

def section(title):
    print(f"\n{'='*65}")
    print(f"  {title}")
    print(f"{'='*65}")

# ==============================================================
section("A. RECONSTRUCCION MINUTO-A-MINUTO")
# ==============================================================
# Para cada partido del Barca, para cada minuto, determinamos
# que jugadores estaban en campo y si alguno es canterano.
#
# Logica:
#  1. Titulares = apariciones que NO entran como suplente (no player_in_id)
#  2. Suplentes entran en el minuto de la sustitucion
#  3. Jugador sale en el minuto de la sustitucion
#  4. Para cada minuto 1..max_min, set de jugadores en campo
#  5. Check: alguno en masia_players?

print("\n  Cargando datos...")

# Todas las apariciones del Barca
appearances = con.execute(f"""
    SELECT a.game_id, a.player_id, a.minutes_played,
           CASE WHEN mp.player_id IS NOT NULL THEN 1 ELSE 0 END AS is_masia
    FROM appearances a
    LEFT JOIN masia_players mp ON mp.player_id = a.player_id
    WHERE a.player_club_id = {BARCA_ID}
""").fetchdf()

# Sustituciones del Barca
subs = con.execute(f"""
    SELECT game_id, minute, player_id AS player_out, player_in_id AS player_in
    FROM game_events
    WHERE type = 'Substitutions' AND club_id = {BARCA_ID}
      AND player_in_id IS NOT NULL
    ORDER BY game_id, minute
""").fetchdf()

# Todos los partidos
games = con.execute("""
    SELECT game_id, date, season, competition_id,
           home_club_id, away_club_id,
           home_club_goals, away_club_goals,
           home_club_name, away_club_name
    FROM games ORDER BY date
""").fetchdf()

# Set de masia player_ids para lookup rapido
masia_ids = set(con.execute("SELECT player_id FROM masia_players").fetchdf()['player_id'])

print(f"  {len(games)} partidos, {len(appearances)} apariciones, {len(subs)} sustituciones")

# ── Reconstruir minuto a minuto ──────────────────────────────
results = []

for _, game in games.iterrows():
    gid = game['game_id']

    # Jugadores que participaron en este partido (Barca)
    game_apps = appearances[appearances['game_id'] == gid].copy()
    if game_apps.empty:
        continue

    # Sustituciones de este partido
    game_subs = subs[subs['game_id'] == gid].copy()

    # Determinar quienes son titulares vs suplentes
    # Un suplente es alguien que aparece como player_in en alguna sustitucion
    subs_in = set(game_subs['player_in'].dropna().astype(int))

    # Titulares = aparecen en acta pero NO entraron como suplentes
    starters = set(game_apps[~game_apps['player_id'].isin(subs_in)]['player_id'])

    # Minuto maximo del partido (al menos 90)
    max_min = max(90, game_apps['minutes_played'].max() if not game_apps.empty else 90)
    if not game_subs.empty:
        max_min = max(max_min, game_subs['minute'].max())

    # Reconstruir minuto a minuto
    on_pitch = set(starters)
    masia_every_minute = True
    masia_count_by_minute = []
    min_masia_count = 11  # inicializar alto

    for minute in range(1, int(max_min) + 1):
        # Procesar sustituciones de este minuto
        minute_subs = game_subs[game_subs['minute'] == minute]
        for _, sub in minute_subs.iterrows():
            p_out = int(sub['player_out']) if pd.notna(sub['player_out']) else None
            p_in  = int(sub['player_in'])  if pd.notna(sub['player_in'])  else None
            if p_out and p_out in on_pitch:
                on_pitch.discard(p_out)
            if p_in:
                on_pitch.add(p_in)

        # Contar canteranos en campo
        masia_on = sum(1 for p in on_pitch if p in masia_ids)
        masia_count_by_minute.append(masia_on)
        min_masia_count = min(min_masia_count, masia_on)

        if masia_on == 0:
            masia_every_minute = False

    # Resultado del partido para el Barca
    if game['home_club_id'] == BARCA_ID:
        gf = game['home_club_goals']
        gc = game['away_club_goals']
    else:
        gf = game['away_club_goals']
        gc = game['home_club_goals']

    if gf > gc:
        resultado = 'Victoria'
    elif gf == gc:
        resultado = 'Empate'
    else:
        resultado = 'Derrota'

    # Total de masia en el acta
    total_masia_acta = game_apps['is_masia'].sum()
    total_players_acta = len(game_apps)
    pct_masia = total_masia_acta / total_players_acta * 100 if total_players_acta > 0 else 0

    avg_masia_on_pitch = sum(masia_count_by_minute) / len(masia_count_by_minute) if masia_count_by_minute else 0

    results.append({
        'game_id':              gid,
        'date':                 game['date'],
        'season':               game['season'],
        'competition':          game['competition_id'],
        'resultado':            resultado,
        'gf':                   gf,
        'gc':                   gc,
        'masia_every_minute':   masia_every_minute,
        'min_masia_on_pitch':   min_masia_count,
        'avg_masia_on_pitch':   round(avg_masia_on_pitch, 2),
        'masia_in_squad':       total_masia_acta,
        'total_in_squad':       total_players_acta,
        'pct_masia_squad':      round(pct_masia, 1),
    })

df = pd.DataFrame(results)
df['date'] = pd.to_datetime(df['date'])
df.to_csv(os.path.join(OUT_DIR, "match_masia_analysis.csv"), index=False)
print(f"\n  Analisis completado: {len(df)} partidos procesados")

# ==============================================================
section("B. EL EXPERIMENTO: Un canterano en CADA minuto?")
# ==============================================================

always = df['masia_every_minute'].sum()
never  = (~df['masia_every_minute']).sum()
print(f"\n  Partidos con AL MENOS 1 canterano TODOS los minutos: {always} / {len(df)} ({always/len(df)*100:.1f}%)")
print(f"  Partidos donde algun minuto no hubo canterano:       {never}")

if never > 0:
    print("\n  Partidos sin canterano en algun minuto:")
    fails = df[~df['masia_every_minute']].sort_values('date')
    for _, r in fails.iterrows():
        g = games[games['game_id'] == r['game_id']].iloc[0]
        label = f"{g['home_club_name'] or '?'} vs {g['away_club_name'] or '?'}"
        print(f"    {r['date'].strftime('%Y-%m-%d')}  {label:<45}  min_masia={r['min_masia_on_pitch']}  masia_acta={r['masia_in_squad']}")

# ==============================================================
section("C. CORRELACION CANTERANOS vs RESULTADO")
# ==============================================================

# C1. Desglose por resultado
print("\n  C1. % Canteranos en acta segun resultado:")
for res in ['Victoria', 'Empate', 'Derrota']:
    sub = df[df['resultado'] == res]
    print(f"    {res:<10}  N={len(sub):>3}  "
          f"media_masia_acta={sub['masia_in_squad'].mean():.2f}  "
          f"media_%={sub['pct_masia_squad'].mean():.1f}%  "
          f"avg_on_pitch={sub['avg_masia_on_pitch'].mean():.2f}")

# C2. Canteranos medios en campo por resultado
print("\n  C2. Media de canteranos simultaneamente en campo:")
for res in ['Victoria', 'Empate', 'Derrota']:
    sub = df[df['resultado'] == res]
    print(f"    {res:<10}  {sub['avg_masia_on_pitch'].mean():.2f} canteranos de media en campo")

# C3. % victorias por franjas de canteranos
print("\n  C3. Resultado segun numero de canteranos en acta:")
df['masia_bin'] = pd.cut(df['masia_in_squad'], bins=[0,2,4,6,8,12], labels=['1-2','3-4','5-6','7-8','9+'])
cross = df.groupby('masia_bin', observed=True).agg(
    partidos=('game_id', 'count'),
    victorias=('resultado', lambda x: (x=='Victoria').sum()),
    empates=('resultado', lambda x: (x=='Empate').sum()),
    derrotas=('resultado', lambda x: (x=='Derrota').sum()),
).reset_index()
cross['pct_win'] = (cross['victorias'] / cross['partidos'] * 100).round(1)
print(f"    {'Masia':<6} {'N':>4}  {'V':>4}  {'E':>4}  {'D':>4}  {'%Win':>6}")
print("    " + "-"*35)
for _, r in cross.iterrows():
    print(f"    {r['masia_bin']:<6} {r['partidos']:>4}  {r['victorias']:>4}  {r['empates']:>4}  {r['derrotas']:>4}  {r['pct_win']:>5}%")

# ==============================================================
section("D. EVOLUCION TEMPORAL")
# ==============================================================

by_season = df.groupby('season').agg(
    partidos=('game_id', 'count'),
    media_masia_acta=('masia_in_squad', 'mean'),
    media_masia_campo=('avg_masia_on_pitch', 'mean'),
    pct_masia=('pct_masia_squad', 'mean'),
    pct_todos_minutos=('masia_every_minute', 'mean'),
).reset_index()
by_season['temp'] = by_season['season'].apply(lambda s: f"{s}/{s+1}")

print("\n  Evolucion por temporada:")
print(f"  {'Temp':<10} {'N':>4}  {'Masia/acta':>10}  {'Masia/campo':>12}  {'%acta':>6}  {'%100min':>8}")
print("  " + "-"*60)
for _, r in by_season.iterrows():
    print(f"  {r['temp']:<10} {r['partidos']:>4}  "
          f"{r['media_masia_acta']:>10.2f}  {r['media_masia_campo']:>12.2f}  "
          f"{r['pct_masia']:>5.1f}%  {r['pct_todos_minutos']*100:>7.1f}%")

# ==============================================================
section("E. POR COMPETICION")
# ==============================================================

comp_names = {
    'ES1': 'LaLiga', 'CL': 'Champions League', 'CDR': 'Copa del Rey',
    'SUC': 'Supercopa', 'EL': 'Europa League', 'FCWC': 'Club World Cup',
    'USC': 'UEFA Super Cup'
}
by_comp = df.groupby('competition').agg(
    partidos=('game_id', 'count'),
    media_masia=('avg_masia_on_pitch', 'mean'),
    pct_100=('masia_every_minute', 'mean'),
).reset_index()
by_comp['name'] = by_comp['competition'].map(comp_names).fillna(by_comp['competition'])

print(f"\n  {'Competicion':<22} {'N':>4}  {'Masia campo':>12}  {'%100min':>8}")
print("  " + "-"*50)
for _, r in by_comp.iterrows():
    print(f"  {r['name']:<22} {r['partidos']:>4}  {r['media_masia']:>12.2f}  {r['pct_100']*100:>7.1f}%")


# ==============================================================
section("F. VISUALIZACIONES")
# ==============================================================

print("\n  Generando graficas...")

# ── F1. Evolucion temporal masia ──────────────────────────────
fig, ax1 = plt.subplots(figsize=(12, 5))
ax2 = ax1.twinx()

ax1.bar(by_season['temp'], by_season['media_masia_acta'], color=BARCA_BLUE, alpha=0.7, label='Masia en acta (media)')
ax2.plot(by_season['temp'], by_season['pct_todos_minutos']*100, color=BARCA_RED, marker='o', linewidth=2.5, label='% partidos con masia 100% minutos')

ax1.set_xlabel('Temporada')
ax1.set_ylabel('Canteranos en acta (media)', color=BARCA_BLUE)
ax2.set_ylabel('% partidos con canterano cada minuto', color=BARCA_RED)
ax1.set_title('Evolucion de La Masia en el FC Barcelona (2012-2023)', fontsize=14, fontweight='bold')
ax1.tick_params(axis='x', rotation=45)

lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper right')

save(fig, "01_evolucion_temporal_masia.png")

# ── F2. Resultado vs canteranos ───────────────────────────────
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# Box plot
order = ['Victoria', 'Empate', 'Derrota']
colors = {'Victoria': '#27ae60', 'Empate': BARCA_GOLD, 'Derrota': BARCA_RED}
sns.boxplot(data=df, x='resultado', y='avg_masia_on_pitch', order=order,
            palette=colors, ax=axes[0])
axes[0].set_title('Canteranos en campo por resultado', fontweight='bold')
axes[0].set_xlabel('Resultado')
axes[0].set_ylabel('Media de canteranos en campo')

# % Win por franja
cross_plot = cross.copy()
axes[1].bar(cross_plot['masia_bin'], cross_plot['pct_win'], color=BARCA_BLUE, alpha=0.8)
axes[1].set_title('% Victorias segun canteranos en acta', fontweight='bold')
axes[1].set_xlabel('Canteranos en acta')
axes[1].set_ylabel('% Victorias')
axes[1].yaxis.set_major_formatter(mticker.PercentFormatter())

plt.tight_layout()
save(fig, "02_resultado_vs_canteranos.png")

# ── F3. Heatmap: canteranos en campo por temporada y competicion ──
pivot = df.groupby(['season', 'competition'])['avg_masia_on_pitch'].mean().reset_index()
pivot['competition'] = pivot['competition'].map(comp_names).fillna(pivot['competition'])
pivot_table = pivot.pivot_table(index='competition', columns='season', values='avg_masia_on_pitch')

fig, ax = plt.subplots(figsize=(14, 5))
sns.heatmap(pivot_table, annot=True, fmt='.1f', cmap='YlOrRd', ax=ax, linewidths=0.5)
ax.set_title('Media de canteranos en campo por competicion y temporada', fontsize=13, fontweight='bold')
ax.set_xlabel('Temporada')
ax.set_ylabel('')
save(fig, "03_heatmap_competicion_temporada.png")

# ── F4. Distribucion de canteranos en campo ───────────────────
fig, ax = plt.subplots(figsize=(10, 5))
sns.histplot(df['avg_masia_on_pitch'], bins=20, kde=True, color=BARCA_BLUE, ax=ax)
ax.axvline(df['avg_masia_on_pitch'].mean(), color=BARCA_RED, linestyle='--', linewidth=2,
           label=f"Media: {df['avg_masia_on_pitch'].mean():.2f}")
ax.set_title('Distribucion: canteranos simultaneamente en campo por partido', fontweight='bold')
ax.set_xlabel('Media de canteranos en campo')
ax.set_ylabel('Frecuencia')
ax.legend()
save(fig, "04_distribucion_canteranos_campo.png")

# ── F5. Timeline: canteranos por partido (scatter) ────────────
fig, ax = plt.subplots(figsize=(14, 5))
color_map = {'Victoria': '#27ae60', 'Empate': BARCA_GOLD, 'Derrota': BARCA_RED}
for res in ['Victoria', 'Empate', 'Derrota']:
    sub = df[df['resultado'] == res]
    ax.scatter(sub['date'], sub['avg_masia_on_pitch'], c=color_map[res],
              label=res, alpha=0.5, s=20)
# Media movil (20 partidos)
df_sorted = df.sort_values('date')
df_sorted['rolling_masia'] = df_sorted['avg_masia_on_pitch'].rolling(20, min_periods=5).mean()
ax.plot(df_sorted['date'], df_sorted['rolling_masia'], color='black', linewidth=2, label='Media movil (20 partidos)')
ax.set_title('Canteranos en campo por partido a lo largo del tiempo', fontweight='bold')
ax.set_xlabel('Fecha')
ax.set_ylabel('Media canteranos en campo')
ax.legend(loc='upper right')
save(fig, "05_timeline_canteranos.png")

# ── F6. Top canteranos por minutos ────────────────────────────
top_masia = con.execute(f"""
    SELECT mp.player_name,
           SUM(a.minutes_played) AS minutos,
           COUNT(DISTINCT a.game_id) AS partidos,
           SUM(a.goals) AS goles
    FROM masia_players mp
    JOIN appearances a ON a.player_id = mp.player_id
    WHERE a.player_club_id = {BARCA_ID}
    GROUP BY mp.player_name
    ORDER BY minutos DESC LIMIT 12
""").fetchdf()

fig, ax = plt.subplots(figsize=(10, 6))
bars = ax.barh(top_masia['player_name'][::-1], top_masia['minutos'][::-1], color=BARCA_BLUE, alpha=0.85)
ax.set_title('Top 12 canteranos por minutos jugados (2012-2023)', fontweight='bold')
ax.set_xlabel('Minutos jugados')
for bar, goles in zip(bars, top_masia['goles'][::-1]):
    ax.text(bar.get_width() + 200, bar.get_y() + bar.get_height()/2,
            f'{int(goles)}g', va='center', fontsize=9, color=BARCA_RED)
save(fig, "06_top_canteranos_minutos.png")

# ── F7. Minutos de la Masia por temporada (stacked: canterano vs fichaje) ──
season_min = con.execute(f"""
    SELECT g.season,
           SUM(CASE WHEN mp.player_id IS NOT NULL THEN a.minutes_played ELSE 0 END) AS min_masia,
           SUM(CASE WHEN mp.player_id IS NULL THEN a.minutes_played ELSE 0 END) AS min_fichaje
    FROM appearances a
    JOIN games g ON g.game_id = a.game_id
    LEFT JOIN masia_players mp ON mp.player_id = a.player_id
    WHERE a.player_club_id = {BARCA_ID}
    GROUP BY g.season ORDER BY g.season
""").fetchdf()
season_min['temp'] = season_min['season'].apply(lambda s: f"{s}/{s+1}")
season_min['pct_masia'] = season_min['min_masia'] / (season_min['min_masia'] + season_min['min_fichaje']) * 100

fig, ax = plt.subplots(figsize=(12, 5))
ax.bar(season_min['temp'], season_min['min_masia'], label='Canteranos', color=BARCA_BLUE, alpha=0.85)
ax.bar(season_min['temp'], season_min['min_fichaje'], bottom=season_min['min_masia'],
       label='Fichajes', color=BARCA_RED, alpha=0.6)
# % line
ax2 = ax.twinx()
ax2.plot(season_min['temp'], season_min['pct_masia'], color=BARCA_GOLD, marker='D',
         linewidth=2.5, label='% minutos canteranos')
ax2.set_ylabel('% minutos canteranos', color=BARCA_GOLD)
ax2.yaxis.set_major_formatter(mticker.PercentFormatter())

ax.set_xlabel('Temporada')
ax.set_ylabel('Minutos totales')
ax.set_title('Minutos: canteranos vs fichajes por temporada', fontsize=13, fontweight='bold')
ax.tick_params(axis='x', rotation=45)
lines1, labels1 = ax.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax.legend(lines1 + lines2, labels1 + labels2, loc='upper right')
save(fig, "07_minutos_masia_vs_fichajes.png")


# ==============================================================
section("G. RESUMEN EJECUTIVO")
# ==============================================================

total_partidos = len(df)
pct_always = df['masia_every_minute'].mean() * 100
avg_campo  = df['avg_masia_on_pitch'].mean()
win_rate_high = df[df['masia_in_squad'] >= 6]['resultado'].value_counts(normalize=True).get('Victoria', 0) * 100
win_rate_low  = df[df['masia_in_squad'] <= 3]['resultado'].value_counts(normalize=True).get('Victoria', 0) * 100

print(f"""
  RESUMEN EJECUTIVO
  -----------------
  Periodo analizado: 2012/13 - 2022/23 ({total_partidos} partidos)

  EXPERIMENTO LA MASIA:
    En el {pct_always:.1f}% de los partidos, hubo al menos 1 canterano
    en campo durante TODOS los minutos del partido.

    Media de canteranos simultaneamente en campo: {avg_campo:.2f}

  CORRELACION CON RESULTADOS:
    % victoria con 6+ canteranos en acta: {win_rate_high:.1f}%
    % victoria con 3 o menos canteranos:  {win_rate_low:.1f}%

  FICHEROS GENERADOS EN output/:
""")

for f in sorted(os.listdir(OUT_DIR)):
    size = os.path.getsize(os.path.join(OUT_DIR, f))
    print(f"    {f:<50}  {size/1024:.0f} KB")

con.close()
print("\nAnalisis completo.")
