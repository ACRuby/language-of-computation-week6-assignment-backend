"""Test setup.

The tests need PostgreSQL running (docker compose up -d db). They use their
own database, library_test, which is created if missing and emptied before
every test, so they never touch the data your teammates see.

"Today" is frozen at TODAY below, so due dates and fines are predictable;
a test can move the clock with the `travel` fixture.
"""
import os
from datetime import date, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import clock, config, db, seed

TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://library:library@localhost:5433/library_test")
TODAY = date(2026, 11, 2)


def _ensure_database(url: str) -> None:
    info = psycopg.conninfo.conninfo_to_dict(url)
    name = info.pop("dbname")
    admin = psycopg.conninfo.make_conninfo(**info, dbname="postgres")
    with psycopg.connect(admin, autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(f'CREATE DATABASE "{name}"')


@pytest.fixture(scope="session")
def client():
    _ensure_database(TEST_URL)
    config.DATABASE_URL = TEST_URL
    config.AUTO_SEED = False
    with TestClient(app_module().app) as c:   # runs startup: opens the pool, creates the tables
        yield c


def app_module():
    import app.main
    return app.main


class Clock:
    def __init__(self):
        self.now = TODAY

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(clock, "today", fake)
    return fake


@pytest.fixture
def travel(frozen_clock):
    """travel(days=30) moves 'today' forward 30 days."""
    def go(days: int):
        frozen_clock.now = frozen_clock.now + timedelta(days=days)
        return frozen_clock.now
    return go


@pytest.fixture(autouse=True)
def empty_database(client):
    with db.connection() as conn:
        seed.reset(conn)


class Library:
    """Shortcuts for making test records through the API itself."""

    def __init__(self, client):
        self.c = client

    def ok(self, response, status=200):
        assert response.status_code == status, response.text
        return response.json()

    def book(self, title="The Test Book", copies=1, cost=20.0, **extra):
        book = self.ok(self.c.post("/books", json={"title": title, **extra}), 201)
        for _ in range(copies):
            self.ok(self.c.post(f"/books/{book['book_id']}/copies", json={"replacement_cost": cost}), 201)
        return self.ok(self.c.get(f"/books/{book['book_id']}"))

    def member(self, first="Ada", last="Reader", membership="Adult"):
        body = {"first_name": first, "last_name": last}
        if membership:
            body["membership_type"] = membership
        return self.ok(self.c.post("/members", json=body), 201)

    def staff(self):
        return self.ok(self.c.post("/staff", json={"first_name": "Sam", "last_name": "Desk"}), 201)

    def supervisor(self):
        return self.ok(self.c.post("/staff", json={"first_name": "Sue", "last_name": "Pervisor",
                                                   "is_supervisor": True}), 201)

    def checkout(self, member_id, copy_id, status=201):
        return self.ok(self.c.post("/loans", json={"member_id": member_id, "copy_id": copy_id}), status)


@pytest.fixture
def lib(client):
    return Library(client)
