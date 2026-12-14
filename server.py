#!/usr/bin/env python3
"""Room to Bloom local website server and SQLite-backed enquiry API."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DB_PATH", ROOT / "room_to_bloom.db"))
PORT = int(os.environ.get("PORT", "8000"))

PROJECTS = [
    ("The Sunday House", "Modern", "Living room · Bengaluru", "photo-1600210492486-724fe5c67fb0", "Soft curves, warm oak, and a little sunshine in every corner.", "modern living room makeover step by step interior design"),
    ("Casa Sol", "Bohemian", "Bedroom · Goa", "photo-1616486338812-3dadae4b4ace", "Collected textures and handmade details for slower mornings.", "boho bedroom makeover step by step interior design"),
    ("The Quiet Corner", "Scandinavian", "Home office · Bengaluru", "photo-1497366754035-f200968a6e72", "A clear-headed work nook with pale wood and thoughtful storage.", "Scandinavian home office makeover step by step"),
    ("Sunday in Bloom", "Classic", "Dining room · Mysuru", "photo-1600210491369-e753d80a41f3", "A timeless gathering spot with rich color and a fresh point of view.", "classic dining room makeover step by step interior design"),
    ("Little Big Living", "Small spaces", "Studio apartment · Mumbai", "photo-1600607687939-ce8a6c2518c", "Smart zones, flexible furniture, and more room to breathe.", "small studio apartment makeover step by step interior design"),
    ("The Greenhouse", "Modern", "Kitchen · Hyderabad", "photo-1600607687920-4e2a09cf159d", "A bright, hardworking kitchen with cheerful color and honest materials.", "modern kitchen renovation step by step interior design"),
]


def connect_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def initialize_db():
    with connect_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL UNIQUE,
                style TEXT NOT NULL,
                room TEXT NOT NULL,
                image TEXT NOT NULL,
                description TEXT NOT NULL,
                video_query TEXT NOT NULL,
                is_featured INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS contact_submissions (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT,
                service TEXT NOT NULL,
                location TEXT,
                budget TEXT,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            );
            CREATE TABLE IF NOT EXISTS career_applications (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                role TEXT NOT NULL,
                portfolio TEXT,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            );
        """)
        db.executemany("""INSERT OR IGNORE INTO projects
            (title,style,room,image,description,video_query) VALUES (?,?,?,?,?,?)""", PROJECTS)


def clean(value, limit):
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


class SiteHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        super().end_headers()

    def send_json(self, status, value):
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/projects":
            with connect_db() as db:
                projects = [dict(row) for row in db.execute(
                    "SELECT id,title,style,room,image,description,video_query FROM projects ORDER BY id")]
            return self.send_json(200, {"projects": projects})
        if path == "/api/health":
            return self.send_json(200, {"ok": True, "service": "Room to Bloom"})
        super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/contact", "/api/career"):
            return self.send_json(404, {"error": "That API route was not found."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 2 or length > 16000:
                return self.send_json(413, {"error": "Please send a shorter form."})
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, json.JSONDecodeError):
            return self.send_json(400, {"error": "Please submit a valid form."})

        name = clean(data.get("name"), 100)
        email = clean(data.get("email"), 254).lower()
        message = clean(data.get("message"), 3000)
        if not name or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(message) < 5:
            return self.send_json(400, {"error": "Please provide your name, a valid email, and a message."})

        with connect_db() as db:
            if path == "/api/contact":
                service = clean(data.get("service"), 80)
                if not service:
                    return self.send_json(400, {"error": "Please choose the service you’re interested in."})
                db.execute("""INSERT INTO contact_submissions
                    (name,email,phone,service,location,budget,message) VALUES (?,?,?,?,?,?,?)""",
                    (name, email, clean(data.get("phone"), 30), service,
                     clean(data.get("location"), 120), clean(data.get("budget"), 80), message))
                response = "Thank you — your enquiry is saved. We’ll be in touch soon."
            else:
                role = clean(data.get("role"), 100)
                portfolio = clean(data.get("portfolio"), 500)
                if not role:
                    return self.send_json(400, {"error": "Please choose your area of work."})
                if portfolio and urlparse(portfolio).scheme not in ("https", "http"):
                    return self.send_json(400, {"error": "Please enter a valid portfolio link."})
                db.execute("""INSERT INTO career_applications
                    (name,email,role,portfolio,message) VALUES (?,?,?,?,?)""",
                    (name, email, role, portfolio, message))
                response = "Thanks for reaching out — your note is saved."
        return self.send_json(201, {"message": response})

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))


if __name__ == "__main__":
    initialize_db()
    print(f"Room to Bloom is ready on port {PORT}")
    print(f"SQLite database: {DB_PATH}")
    ThreadingHTTPServer(("0.0.0.0", PORT), SiteHandler).serve_forever()
