"""The FastAPI application: start here.

When the API starts it (1) connects to PostgreSQL, (2) creates any missing
tables from schema.sql, (3) loads books.csv and the sample data if the
database is empty, and (4) expires any uncollected holds.

Interactive docs: http://localhost:8000/docs
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import circulation, config, db, errors, seed
from app.routers import books, catalog, fines_reservations, loans, overview, people

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.open_pool()
    with db.connection() as conn:
        db.apply_schema(conn)
    if config.AUTO_SEED:
        with db.connection() as conn:
            if seed.is_empty(conn):
                log.info("Empty database: loading books.csv and sample data (takes a few seconds)...")
                counts = seed.seed(conn)
                log.info("Loaded: %s", ", ".join(f"{n} {t}" for t, n in counts.items()))
    with db.connection() as conn:
        circulation.expire_uncollected_holds(conn)
    yield
    db.close_pool()


app = FastAPI(
    title="Library API",
    version="1.0.0",
    description=(
        "Books, copies, authors, members, loans, fines and reservations for the "
        "Language of Computation week 6 assignment. See FRONTEND_GUIDE.md in the repository."
    ),
    lifespan=lifespan,
)

# CORS: browsers block a page on one address (your frontend, e.g. localhost:5173)
# from reading answers from another (this API, localhost:8000) unless the API
# says it's allowed. This says any page may call it, which is fine on localhost
# for a class project but not for a real deployment.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

errors.register(app)

for module in (overview, books, catalog, people, loans, fines_reservations):
    app.include_router(module.router)
