"""Authors, publishers and categories."""
from fastapi import APIRouter, Depends, Query, Response

from app import db, queries
from app.errors import Conflict, NotFound
from app.models import (Author, AuthorDetail, AuthorIn, AuthorUpdate, Category, CategoryIn, CategoryUpdate, Page,
                        Publisher, PublisherIn, PublisherUpdate)
from app.queries import Paging

router = APIRouter()

# --- Authors -------------------------------------------------------------------

AUTHOR_SELECT = """SELECT a.author_id, a.first_name, a.last_name, concat_ws(' ', a.first_name, a.last_name) AS name,
                          a.birth_year, a.death_year, a.nationality,
                          (SELECT count(*)::int FROM book_authors ba WHERE ba.author_id = a.author_id) AS book_count"""


def _get_author(conn, author_id: int) -> dict:
    author = conn.execute(f"{AUTHOR_SELECT} FROM authors a WHERE a.author_id = %s", (author_id,)).fetchone()
    if author is None:
        raise NotFound("Author", author_id)
    author["books"] = conn.execute(
        """SELECT b.book_id, b.title, b.publication_year, b.small_image_url
           FROM book_authors ba JOIN books b ON b.book_id = ba.book_id
           WHERE ba.author_id = %s ORDER BY b.publication_year NULLS LAST, b.title""",
        (author_id,),
    ).fetchall()
    return author


@router.get("/authors", response_model=Page[Author], tags=["Authors"])
def list_authors(q: str | None = Query(None, description="Search by name"), paging: Paging = Depends()):
    cond, params = [], {}
    if q:
        cond.append("concat_ws(' ', a.first_name, a.last_name) ILIKE %(q)s")
        params["q"] = f"%{q.strip()}%"
    with db.connection() as conn:
        return queries.paged(conn, AUTHOR_SELECT, "FROM authors a " + queries.where(cond),
                             "lower(a.last_name), lower(a.first_name), a.author_id", params, paging)


@router.get("/authors/{author_id}", response_model=AuthorDetail, tags=["Authors"])
def get_author(author_id: int):
    with db.connection() as conn:
        return _get_author(conn, author_id)


def _check_author_name(first, last):
    if not (first or "").strip() and not (last or "").strip():
        raise Conflict("An author needs a first name or a last name.")


@router.post("/authors", response_model=AuthorDetail, status_code=201, tags=["Authors"])
def create_author(body: AuthorIn):
    _check_author_name(body.first_name, body.last_name)
    with db.connection() as conn:
        author_id = conn.execute(
            """INSERT INTO authors (first_name, last_name, birth_year, death_year, nationality)
               VALUES (%(first_name)s, %(last_name)s, %(birth_year)s, %(death_year)s, %(nationality)s)
               RETURNING author_id""",
            body.model_dump(),
        ).fetchone()["author_id"]
        return _get_author(conn, author_id)


@router.patch("/authors/{author_id}", response_model=AuthorDetail, tags=["Authors"])
def update_author(author_id: int, body: AuthorUpdate):
    changes = body.model_dump(exclude_unset=True)
    with db.connection() as conn:
        current = conn.execute("SELECT first_name, last_name FROM authors WHERE author_id = %s FOR UPDATE",
                               (author_id,)).fetchone()
        if current is None:
            raise NotFound("Author", author_id)
        merged = {**current, **changes}
        _check_author_name(merged["first_name"], merged["last_name"])
        db.update_row(conn, "authors", "author_id", author_id, changes)
        return _get_author(conn, author_id)


@router.delete("/authors/{author_id}", status_code=204, tags=["Authors"])
def delete_author(author_id: int):
    """Only an author with no books can be deleted."""
    with db.connection() as conn:
        if conn.execute("SELECT 1 FROM authors WHERE author_id = %s", (author_id,)).fetchone() is None:
            raise NotFound("Author", author_id)
        if conn.execute("SELECT 1 FROM book_authors WHERE author_id = %s LIMIT 1", (author_id,)).fetchone():
            raise Conflict("This author still has books, so they can't be deleted.")
        conn.execute("DELETE FROM authors WHERE author_id = %s", (author_id,))
    return Response(status_code=204)


# --- Publishers ----------------------------------------------------------------

PUBLISHER_SELECT = """SELECT p.*, (SELECT count(*)::int FROM books b WHERE b.publisher_id = p.publisher_id) AS book_count
                      FROM publishers p"""


def _get_publisher(conn, publisher_id: int) -> dict:
    row = conn.execute(f"{PUBLISHER_SELECT} WHERE p.publisher_id = %s", (publisher_id,)).fetchone()
    if row is None:
        raise NotFound("Publisher", publisher_id)
    return row


@router.get("/publishers", response_model=list[Publisher], tags=["Publishers"])
def list_publishers():
    """All publishers (there are only a handful, so this list isn't paged)."""
    with db.connection() as conn:
        return conn.execute(f"{PUBLISHER_SELECT} ORDER BY lower(p.publisher_name)").fetchall()


@router.get("/publishers/{publisher_id}", response_model=Publisher, tags=["Publishers"])
def get_publisher(publisher_id: int):
    with db.connection() as conn:
        return _get_publisher(conn, publisher_id)


@router.post("/publishers", response_model=Publisher, status_code=201, tags=["Publishers"])
def create_publisher(body: PublisherIn):
    with db.connection() as conn:
        publisher_id = conn.execute(
            """INSERT INTO publishers (publisher_name, city, state, country, website)
               VALUES (%(publisher_name)s, %(city)s, %(state)s, %(country)s, %(website)s) RETURNING publisher_id""",
            body.model_dump(),
        ).fetchone()["publisher_id"]
        return _get_publisher(conn, publisher_id)


@router.patch("/publishers/{publisher_id}", response_model=Publisher, tags=["Publishers"])
def update_publisher(publisher_id: int, body: PublisherUpdate):
    changes = body.model_dump(exclude_unset=True)
    if "publisher_name" in changes and changes["publisher_name"] is None:
        raise Conflict("A publisher must have a name.")
    with db.connection() as conn:
        _get_publisher(conn, publisher_id)
        db.update_row(conn, "publishers", "publisher_id", publisher_id, changes)
        return _get_publisher(conn, publisher_id)


@router.delete("/publishers/{publisher_id}", status_code=204, tags=["Publishers"])
def delete_publisher(publisher_id: int):
    """Only a publisher with no books can be deleted."""
    with db.connection() as conn:
        if _get_publisher(conn, publisher_id)["book_count"]:
            raise Conflict("This publisher still has books, so it can't be deleted.")
        conn.execute("DELETE FROM publishers WHERE publisher_id = %s", (publisher_id,))
    return Response(status_code=204)


# --- Categories ----------------------------------------------------------------

CATEGORY_SELECT = """SELECT c.*, (SELECT count(*)::int FROM books b WHERE b.category_id = c.category_id) AS book_count
                     FROM categories c"""


def _get_category(conn, category_id: int) -> dict:
    row = conn.execute(f"{CATEGORY_SELECT} WHERE c.category_id = %s", (category_id,)).fetchone()
    if row is None:
        raise NotFound("Category", category_id)
    return row


@router.get("/categories", response_model=list[Category], tags=["Categories"])
def list_categories():
    """All categories (genres), not paged."""
    with db.connection() as conn:
        return conn.execute(f"{CATEGORY_SELECT} ORDER BY lower(c.category_name)").fetchall()


@router.get("/categories/{category_id}", response_model=Category, tags=["Categories"])
def get_category(category_id: int):
    with db.connection() as conn:
        return _get_category(conn, category_id)


@router.post("/categories", response_model=Category, status_code=201, tags=["Categories"])
def create_category(body: CategoryIn):
    with db.connection() as conn:
        category_id = conn.execute(
            "INSERT INTO categories (category_name, description) VALUES (%(category_name)s, %(description)s) RETURNING category_id",
            body.model_dump(),
        ).fetchone()["category_id"]
        return _get_category(conn, category_id)


@router.patch("/categories/{category_id}", response_model=Category, tags=["Categories"])
def update_category(category_id: int, body: CategoryUpdate):
    changes = body.model_dump(exclude_unset=True)
    if "category_name" in changes and changes["category_name"] is None:
        raise Conflict("A category must have a name.")
    with db.connection() as conn:
        _get_category(conn, category_id)
        db.update_row(conn, "categories", "category_id", category_id, changes)
        return _get_category(conn, category_id)


@router.delete("/categories/{category_id}", status_code=204, tags=["Categories"])
def delete_category(category_id: int):
    """Only a category with no books can be deleted."""
    with db.connection() as conn:
        if _get_category(conn, category_id)["book_count"]:
            raise Conflict("This category still has books, so it can't be deleted.")
        conn.execute("DELETE FROM categories WHERE category_id = %s", (category_id,))
    return Response(status_code=204)
