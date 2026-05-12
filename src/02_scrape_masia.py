"""
Scraper: FC Barcelona - Former academy players (La Masia)
Fuente: transfermarkt.us, sin filtro de competicion (wettbewerb_id=gesamt)
Salida:  masia_players_raw.csv  +  poblacion de masia_players en barca_db.duckdb
"""

import os
import time
import re
import csv
import duckdb
from html.parser import HTMLParser

try:
    import requests
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

try:
    from bs4 import BeautifulSoup
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "beautifulsoup4"])
    from bs4 import BeautifulSoup

# ─── CONFIG ───────────────────────────────────────────────────
BASE_URL = (
    "https://www.transfermarkt.us/fc-barcelona/jugendarbeit/verein/131"
    "/wettbewerb_id/gesamt/option/0/art/0/plus/0/galerie/0"
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.transfermarkt.us/",
}
ROOT       = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_CSV = os.path.join(ROOT, "data", "raw", "masia_players_raw.csv")
DB_PATH    = os.path.join(ROOT, "barca_db.duckdb")
DELAY      = 1.5   # seconds between requests (be polite)

# ─── PARSER ───────────────────────────────────────────────────
def parse_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", class_="items")
    if not table:
        return []

    players = []
    seen = set()
    for row in table.find("tbody").find_all("tr"):
        name_cell = row.find("td", class_="hauptlink")
        if not name_cell:
            continue
        a = name_cell.find("a", href=True)
        if not a:
            continue
        m = re.search(r"/spieler/(\d+)", a["href"])
        if not m:
            continue
        player_id = int(m.group(1))
        if player_id in seen:
            continue
        seen.add(player_id)

        cells = [td.get_text(" ", strip=True) for td in row.find_all("td")]
        # Typical column layout: [shirt, img, name, position, ?, birth_year, ?, ?, appearances/mv, mv]
        name      = a.get_text(strip=True)
        position  = cells[3] if len(cells) > 3 else ""
        birth_year = cells[5] if len(cells) > 5 else ""

        players.append({
            "player_id":  player_id,
            "name":       name,
            "position":   position,
            "birth_year": birth_year,
        })
    return players


# ─── SCRAPE ALL PAGES ─────────────────────────────────────────
def get_last_page(html: str) -> int:
    soup = BeautifulSoup(html, "html.parser")
    pagination = soup.find("ul", class_="tm-pagination")
    if not pagination:
        return 1
    last = 1
    for a in pagination.find_all("a", href=True):
        m = re.search(r"/page/(\d+)", a["href"])
        if m:
            last = max(last, int(m.group(1)))
    return last


session = requests.Session()
session.headers.update(HEADERS)

print("Fetching page 1...")
r = session.get(BASE_URL, timeout=15)
r.raise_for_status()
all_players = parse_page(r.text)
last_page   = get_last_page(r.text)
print(f"  -> {len(all_players)} players on p.1  |  {last_page} pages total")

for page in range(2, last_page + 1):
    url = f"{BASE_URL}/page/{page}"
    print(f"Fetching page {page}/{last_page}...", end=" ")
    try:
        r = session.get(url, timeout=15)
        r.raise_for_status()
        players = parse_page(r.text)
        all_players.extend(players)
        print(f"{len(players)} players  (running total: {len(all_players)})")
    except Exception as e:
        print(f"ERROR: {e}")
    time.sleep(DELAY)

# ─── DEDUPLICATE (keep first occurrence) ──────────────────────
seen_ids = set()
deduped  = []
for p in all_players:
    if p["player_id"] not in seen_ids:
        seen_ids.add(p["player_id"])
        deduped.append(p)

print(f"\nTotal unique players: {len(deduped)}")

# ─── WRITE CSV ────────────────────────────────────────────────
with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["player_id", "name", "position", "birth_year"])
    w.writeheader()
    w.writerows(deduped)
print(f"Saved: {OUTPUT_CSV}")

# ─── POPULATE masia_players IN DUCKDB ─────────────────────────
con = duckdb.connect(DB_PATH)

# Clear and reload
con.execute("DELETE FROM masia_players")
con.execute(f"""
    INSERT INTO masia_players (player_id, player_name, source)
    SELECT CAST(player_id AS INTEGER), name, 'transfermarkt_jugendarbeit'
    FROM read_csv_auto('{OUTPUT_CSV.replace(chr(92), "/")}')
""")

total = con.execute("SELECT COUNT(*) FROM masia_players").fetchone()[0]
print(f"masia_players populated: {total} rows")

# ─── STATS: how many overlap with our appearances? ────────────
matched = con.execute("""
    SELECT COUNT(DISTINCT mp.player_id)
    FROM masia_players mp
    INNER JOIN appearances a ON a.player_id = mp.player_id
    WHERE a.player_club_id = 131
""").fetchone()[0]

print(f"Masia players with appearances for Barca in our dataset: {matched}")

print("\nSample - masia players with most Barca appearances in dataset:")
rows = con.execute("""
    SELECT mp.player_name,
           COUNT(DISTINCT a.game_id) AS partidos,
           SUM(a.goals)              AS goles,
           SUM(a.minutes_played)     AS minutos
    FROM masia_players mp
    JOIN appearances a ON a.player_id = mp.player_id
    WHERE a.player_club_id = 131
    GROUP BY mp.player_name
    ORDER BY partidos DESC
    LIMIT 15
""").fetchall()
for r in rows:
    print(f"  {r[0]:<30} {r[1]:>4} partidos  {r[2]:>4} goles  {r[3]:>6} min")

con.close()
print("\nDone.")
