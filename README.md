# La Masia en cada minuto

Verificacion cuantitativa de la afirmacion de que el FC Barcelona ha contado con al menos un jugador formado en La Masia sobre el terreno de juego durante cada minuto de cada partido oficial.

**Resultado: 488 de 488 partidos (100%) tuvieron al menos un canterano en el campo durante cada minuto.**

![Evolucion temporal](output/01_evolucion_temporal_masia.png)

## Resultados principales

| Metrica | Valor |
|---|---|
| Partidos analizados | 488 (temporadas 2014/15 a 2022/23) |
| Partidos con canterano todos los minutos | 488 (100%) |
| Media de canteranos simultaneamente en campo | 4.67 |
| % victoria con 9+ canteranos en acta | 76.5% |
| % victoria con 1-2 canteranos en acta | 33.3% |

## Estructura del proyecto

```
.
├── src/
│   ├── 01_etl.py              # ETL: carga CSVs -> DuckDB
│   ├── 02_scrape_masia.py     # Scraping de canteranos (Transfermarkt)
│   ├── 03_eda.py              # Analisis exploratorio + limpieza
│   ├── 04_analysis.py         # Analisis principal + visualizaciones
│   └── consulta.py            # Interfaz interactiva para consultar la BD
├── data/
│   └── raw/
│       ├── masia_players_raw.csv          # 1.027 canteranos (scraping)
│       ├── masia_players_1966_plus.csv    # 855 canteranos (limpieza)
│       └── *.csv                          # 8 CSVs originales (no incluidos, ver abajo)
├── output/
│   ├── 01_evolucion_temporal_masia.png
│   ├── 02_resultado_vs_canteranos.png
│   ├── 03_heatmap_competicion_temporada.png
│   ├── 04_distribucion_canteranos_campo.png
│   ├── 05_timeline_canteranos.png
│   ├── 06_top_canteranos_minutos.png
│   ├── 07_minutos_masia_vs_fichajes.png
│   └── match_masia_analysis.csv           # Datos por partido (488 filas)
├── docs/
│   ├── paper_masia.tex        # Documento formato paper (LaTeX)
│   ├── paper_masia.pdf        # PDF compilado
│   └── notebook_masia.ipynb   # Notebook descriptivo
├── requirements.txt
└── README.md
```

## Dataset

Los datos proceden de [Transfermarkt via Kaggle](https://www.kaggle.com/datasets/davidcariboo/player-scores) (8 ficheros CSV, ~177 MB). No se incluyen en el repositorio por su tamano.

Para reproducir el analisis, descarga el dataset y coloca los 8 CSV en `data/raw/`:

- `appearances.csv`
- `club_games.csv`
- `clubs.csv`
- `competitions.csv`
- `game_events.csv`
- `games.csv`
- `player_valuations.csv`
- `players.csv`

La lista de canteranos (`masia_players_raw.csv`) se obtiene mediante scraping y si esta incluida.

## Reproduccion

```bash
# Instalar dependencias
pip install -r requirements.txt

# 1. ETL: crear BD desde CSVs (requiere los 8 CSV en data/raw/)
python src/01_etl.py

# 2. Scraping: obtener lista de canteranos de Transfermarkt
python src/02_scrape_masia.py

# 3. EDA: exploracion + limpieza de masia_players
python src/03_eda.py

# 4. Analisis principal: experimento + visualizaciones
python src/04_analysis.py
```

## Consulta interactiva

```bash
# Modo interactivo (REPL)
python src/consulta.py

# Consulta directa
python src/consulta.py "jugador messi"
python src/consulta.py goleadores
python src/consulta.py "temporada 2020"
```

Atajos disponibles: `tablas`, `partidos`, `masia`, `goleadores`, `temporada XXXX`, `jugador NOMBRE`, `partido FECHA`, `exportar`.

## Metodologia

1. **Reconstruccion minuto a minuto**: para cada partido se identifica quienes son titulares (aparecen en acta pero no entran como suplentes) y se procesan las sustituciones minuto a minuto.
2. **Censo de canteranos**: 1.027 jugadores extraidos de la pagina `jugendarbeit` de Transfermarkt, filtrados a 855 tras eliminar nacidos en 1965 o antes.
3. **Cruce**: en cada minuto se comprueba si alguno de los jugadores en campo pertenece al censo.

## Visualizaciones

| Grafica | Descripcion |
|---|---|
| 01 | Evolucion temporal: canteranos en acta + % cobertura 100% |
| 02 | Correlacion resultado vs canteranos (boxplot + barras) |
| 03 | Heatmap: canteranos por competicion y temporada |
| 04 | Distribucion de canteranos simultaneamente en campo |
| 05 | Timeline partido a partido con media movil |
| 06 | Top 12 canteranos por minutos jugados |
| 07 | Minutos canteranos vs fichajes por temporada |

## Limitaciones

- Las temporadas 2012/13 y 2013/14 tienen partidos pero no datos de apariciones de jugadores.
- El periodo 2002-2014 y las temporadas 2023/24 en adelante no estan cubiertas por el dataset.
- La correlacion canteranos-resultado no implica causalidad.

## Esquema de la BD (DuckDB)

```
games              607 partidos del Barca (2012-2023)
competitions         7 competiciones
clubs               59 clubs (Barca + rivales)
club_games       1.214 filas (ambos equipos por partido)
appearances     13.467 apariciones de jugadores
players          1.791 jugadores
game_events      5.994 sustituciones y goles
player_valuations  833 valoraciones de mercado
masia_players      855 canteranos (post-limpieza)
```

## Tecnologias

Python 3.10+ | DuckDB | pandas | matplotlib | seaborn | BeautifulSoup | LaTeX
