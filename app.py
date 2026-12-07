import platform
import sys
import sqlite3
import random
from flask import Flask, render_template, jsonify
from contextlib import closing
import os
from visualizer import generate_collatz_image

app = Flask(__name__)

print("Working directory:", os.getcwd())
print("Flask root path:", app.root_path)
print("Template folder:", app.template_folder)
print("Templates exist:", os.path.exists(
    os.path.join(app.root_path, 'templates', 'index.html')
))

DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "collatz.db")
POKEMON_DATABASE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "Pokemon-flask",
    "pokemon.db"
)

if not os.path.isfile(POKEMON_DATABASE):
    raise FileNotFoundError(
        f"Pokemon database not found: {POKEMON_DATABASE}"
    )

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

with closing(get_db()) as conn:
    conn.execute("""
    CREATE TABLE IF NOT EXISTS collatz_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        starting_number INTEGER,
        iterations INTEGER,
        max_value INTEGER,
        pokemon_id INTEGER,
        pokemon_name TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    columns = [
        column[1] for column in
        conn.execute("PRAGMA table_info(collatz_records)").fetchall()
    ]

    if "pokemon_id" not in columns:
        conn.execute("ALTER TABLE collatz_records ADD COLUMN pokemon_id INTEGER")

    if "pokemon_name" not in columns:
        conn.execute("ALTER TABLE collatz_records ADD COLUMN pokemon_name TEXT")
    conn.commit()

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/play', methods=['POST'])
def play():
    # Get available Pokémon
    with closing(sqlite3.connect(POKEMON_DATABASE)) as pokemon_conn:
        pokemon = pokemon_conn.execute("""
            SELECT id, name
            FROM pokemon
        """).fetchall()
    if not pokemon:
        return jsonify({"error": "No Pokémon found"}), 500
    # Generate a starting number that hasn't been used before
    while True:
        start = random.randint(1, 1000000)
        with closing(get_db()) as conn:
            existing = conn.execute("""
                SELECT 1
                FROM collatz_records
                WHERE starting_number = ?
                LIMIT 1
            """, (start,)).fetchone()
        if existing is None:
            break
    # Assign a random Pokémon
    selected_pokemon = random.choice(pokemon)
    pokemon_id = selected_pokemon[0]
    pokemon_name = selected_pokemon[1]
    original = start
    sequence = []
    max_value = start
    # Calculate Collatz sequence
    while start != 1:
        sequence.append(start)
        if start % 2 == 0:
            start //= 2
        else:
            start = (3 * start) + 1
        max_value = max(max_value, start)
    sequence.append(1)
    iterations = len(sequence) - 1
    image_folder = os.path.join(app.root_path, 'static', 'images')
    image_url = generate_collatz_image(
        sequence, original, max_value, image_folder
    )

    with closing(get_db()) as conn:
        with conn:
            conn.execute("""
                INSERT INTO collatz_records
                (starting_number, iterations, max_value, pokemon_id, pokemon_name)
                VALUES (?, ?, ?, ?, ?)
            """, (
                original,
                iterations,
                max_value,
                pokemon_id,
                pokemon_name
            ))
            leaderboard = conn.execute("""
                SELECT starting_number, iterations, max_value, pokemon_id, pokemon_name, created_at
                FROM collatz_records
                ORDER BY iterations DESC, id ASC
                LIMIT 10
            """).fetchall()

    return jsonify({
        "starting_number": original,
        "pokemon_id": pokemon_id,
        "pokemon_name": pokemon_name,
        "sequence": sequence,
        "iterations": iterations,
        "max_value": max_value,
        "image_url": image_url,
        "leaderboard": [dict(row) for row in leaderboard]
    })

@app.route('/leaderboard', methods=['GET'])
def get_leaderboard():
    with closing(get_db()) as conn:
        leaderboard = conn.execute("""
            SELECT starting_number, iterations, max_value, pokemon_id, pokemon_name, created_at
            FROM collatz_records
            ORDER BY iterations DESC, id ASC
            LIMIT 10
        """).fetchall()
    return jsonify({
        "leaderboard": [dict(row) for row in leaderboard]
    })

with closing(sqlite3.connect(POKEMON_DATABASE)) as conn:
    tables = conn.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table'
    """).fetchall()
    for table in tables:
        print("Table:", table[0])
        columns = conn.execute(
            f'PRAGMA table_info("{table[0]}")'
        ).fetchall()
        print("Columns:", [column[1] for column in columns])

@app.route('/auction_history', methods=['GET'])
def auction_history():

    with closing(get_db()) as conn:
        auctions = conn.execute("""
            SELECT id, starting_number, iterations, max_value,
                   pokemon_id, pokemon_name, created_at
            FROM collatz_records
            WHERE pokemon_id IS NOT NULL
            ORDER BY created_at DESC
        """).fetchall()
    return jsonify({
        "auction_history": [dict(row) for row in auctions]
    })

@app.route('/auction_history/<int:pokemon_id>', methods=['GET'])
def pokemon_auction_history(pokemon_id):
    with closing(get_db()) as conn:
        auctions = conn.execute("""
            SELECT id, starting_number, iterations, max_value,
                   pokemon_id, pokemon_name, created_at
            FROM collatz_records
            WHERE pokemon_id = ?
            ORDER BY created_at DESC
        """, (pokemon_id,)).fetchall()
    return jsonify({
        "pokemon_id": pokemon_id,
        "auction_history": [dict(row) for row in auctions]
    })

@app.route('/system_info')
def system_info():
    conn = sqlite3.connect(DATABASE)

    info = {
        "python": platform.python_implementation(),
        "version": platform.python_version(),
        "database": DATABASE,
        "sqlite": sqlite3.sqlite_version,
        "status": "CONNECTED"
    }
    conn.close()

    return jsonify(info)
if __name__ == '__main__':
    app.run(debug=True, port=5001, threaded=True)