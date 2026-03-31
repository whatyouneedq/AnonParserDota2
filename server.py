import sqlite3
from flask import Flask, request, jsonify
import os
from datetime import datetime

app = Flask(__name__)
DB_FILE = "anons.db"


def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS anon_matches (
            anon_id INTEGER NOT NULL,
            match_id INTEGER NOT NULL,
            first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            source TEXT,
            PRIMARY KEY (anon_id, match_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workers (
            worker_id TEXT PRIMARY KEY,
            last_seen TIMESTAMP,
            total_submitted INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


@app.route('/submit', methods=['POST'])
def submit_data():
    data = request.json
    worker_id = data.get('worker_id')
    anon_matches = data.get('anon_matches', [])  # [(anon_id, match_id), ...]

    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO workers (worker_id, last_seen, total_submitted)
        VALUES (?, ?, ?)
        ON CONFLICT(worker_id) DO UPDATE SET
            last_seen = excluded.last_seen,
            total_submitted = total_submitted + excluded.total_submitted
    """, (worker_id, datetime.now().isoformat(), len(anon_matches)))

    added = 0
    for anon_id, match_id in anon_matches:
        try:
            cursor.execute(
                "INSERT INTO anon_matches (anon_id, match_id, source) VALUES (?, ?, ?)",
                (anon_id, match_id, worker_id)
            )
            added += 1
        except sqlite3.IntegrityError:
            pass

    conn.commit()
    conn.close()

    return jsonify({
        "status": "ok",
        "received": len(anon_matches),
        "new": added
    })


@app.route('/stats')
def get_stats():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(DISTINCT anon_id) FROM anon_matches")
    total_anons = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM anon_matches")
    total_connections = cursor.fetchone()[0]

    cursor.execute("SELECT worker_id, total_submitted FROM workers")
    workers = dict(cursor.fetchall())

    conn.close()

    return jsonify({
        "total_anons": total_anons,
        "total_connections": total_connections,
        "workers": workers
    })


@app.route('/<int:anon_id>')
def get_anon(anon_id):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT match_id FROM anon_matches WHERE anon_id = ?",
        (anon_id,)
    )
    matches = [row[0] for row in cursor.fetchall()]
    conn.close()
    return jsonify({"anon_id": anon_id, "matches": matches})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000)