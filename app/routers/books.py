"""Books (catalog titles) and their physical copies."""
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from psycopg import Connection

from app import circulation, db, isbn, queries
from app.errors import Conflict, Invalid, NotFound
from app.models import BookDetail, BookIn, BookSummary, BookUpdate, Copy, CopyIn, CopyStatus, CopyUpdate, CopyWithBook, Page
from app.queries import Paging

router = APIRouter(tags=["Books and copies"])

BOOK_SORTS = {
    "popular": "b.ratings_count DESC NULLS LAST, b.book_id",
    "title": "lower(b.title), b.book_id",
    "rating": "b.average_rating DESC NULLS LAST, b.book_id",
    "newest": "b.publication_year DESC NULLS LAST, b.book_id",
    "oldest": "b.publication_year ASC NULLS LAST, b.book_id",
    "recently_added": "b.date_added DESC, b.book_id DESC",
}


@router.get("/books", response_model=Page[BookSummary])
def list_books(
    q: str | None = Query(None, description="Search title, author name, ISBN or ISBN-13"),
    author_id: int | None = None,
    category_id: int | None = None,
    publisher_id: int | None = None,
    language: str | None = Query(None, description="Language code from books.csv, e.g. eng, en-US, spa"),
    available: bool | None = Query(None, description="true = only books with a copy on the shelf now"),
    sort: Literal["popular", "title", "rating", "newest", "oldest", "recently_added"] = "popular",
    paging: Paging = Depends(),
):
    cond, params = [], {}
    if q:
        cond.append("""(b.title ILIKE %(q)s OR b.isbn = %(q_exact)s OR b.isbn13 = %(q_exact)s
                        OR EXISTS (SELECT 1 FROM book_authors ba JOIN authors a ON a.author_id = ba.author_id
                                   WHERE ba.book_id = b.book_id
                                     AND concat_ws(' ', a.first_name, a.last_name) ILIKE %(q)s))""")
        params["q"] = f"%{q.strip()}%"
        params["q_exact"] = isbn.clean(q)
    if author_id is not None:
        cond.append("EXISTS (SELECT 1 FROM book_authors ba WHERE ba.book_id = b.book_id AND ba.author_id = %(author_id)s)")
        params["author_id"] = author_id
    if category_id is not None:
        cond.append("b.category_id = %(category_id)s")
        params["category_id"] = category_id
    if publisher_id is not None:
        cond.append("b.publisher_id = %(publisher_id)s")
        params["publisher_id"] = publisher_id
    if language:
        cond.append("b.language = %(language)s")
        params["language"] = language
    if available is not None:
        on_shelf = "EXISTS (SELECT 1 FROM book_copies bc WHERE bc.book_id = b.book_id AND bc.copy_status = 'Available')"
        cond.append(on_shelf if available else f"NOT {on_shelf}")

    # Pick this page's books first (fast: only the books table), then add
    # authors, category, publisher and copy counts to just those 20 or so.
    # Adding them first would mean working them out for all 10,000 books.
    from_where = "FROM books b " + queries.where(cond)
    order = BOOK_SORTS[sort]
    page_of_books = f"SELECT b.* {from_where} ORDER BY {order} LIMIT %(_limit)s OFFSET %(_offset)s"
    with db.connection() as conn:
        total = conn.execute(f"SELECT count(*) AS n {from_where}", params).fetchone()["n"]
        rows = conn.execute(
            f"{queries.BOOK_SELECT} FROM ({page_of_books}) b {queries.BOOK_JOINS} ORDER BY {order}",
            {**params, "_limit": paging.limit, "_offset": paging.offset},
        ).fetchall()
    return paging.result(rows, total)


@router.get("/books/{book_id}", response_model=BookDetail)
def get_book(book_id: int):
    with db.connection() as conn:
        book = queries.get_book(conn, book_id)
    if book is None:
        raise NotFound("Book", book_id)
    return book


def _check_isbns(fields: dict) -> None:
    if fields.get("isbn"):
        value = isbn.clean(fields["isbn"])
        if not isbn.is_valid_isbn10(value):
            raise Invalid(f"'{fields['isbn']}' is not a valid ISBN-10 (check digit or length is wrong).")
        fields["isbn"] = value
    if fields.get("isbn13"):
        value = isbn.clean(fields["isbn13"])
        if not isbn.is_valid_isbn13(value):
            raise Invalid(f"'{fields['isbn13']}' is not a valid ISBN-13 (check digit, prefix or length is wrong).")
        fields["isbn13"] = value


def _check_refs(conn: Connection, fields: dict) -> None:
    for key, table, label in (("publisher_id", "publishers", "Publisher"), ("category_id", "categories", "Category")):
        if fields.get(key) is not None:
            if conn.execute(f"SELECT 1 FROM {table} WHERE {key} = %s", (fields[key],)).fetchone() is None:
                raise NotFound(label, fields[key])


def _set_authors(conn: Connection, book_id: int, author_ids: list[int]) -> None:
    if len(set(author_ids)) != len(author_ids):
        raise Conflict("The same author is listed twice.")
    for author_id in author_ids:
        if conn.execute("SELECT 1 FROM authors WHERE author_id = %s", (author_id,)).fetchone() is None:
            raise NotFound("Author", author_id)
    conn.execute("DELETE FROM book_authors WHERE book_id = %s", (book_id,))
    for order, author_id in enumerate(author_ids, start=1):
        conn.execute("INSERT INTO book_authors (book_id, author_id, author_order) VALUES (%s, %s, %s)",
                     (book_id, author_id, order))


@router.post("/books", response_model=BookDetail, status_code=201)
def create_book(body: BookIn):
    fields = body.model_dump(exclude={"author_ids"})
    _check_isbns(fields)
    if fields.get("isbn") and not fields.get("isbn13"):
        fields["isbn13"] = isbn.isbn10_to_isbn13(fields["isbn"])   # same rule as the books.csv loader
    with db.connection() as conn:
        _check_refs(conn, fields)
        cols = ", ".join(fields)
        marks = ", ".join(f"%({c})s" for c in fields)
        book_id = conn.execute(f"INSERT INTO books ({cols}) VALUES ({marks}) RETURNING book_id", fields).fetchone()["book_id"]
        _set_authors(conn, book_id, body.author_ids)
        return queries.get_book(conn, book_id)


@router.patch("/books/{book_id}", response_model=BookDetail)
def update_book(book_id: int, body: BookUpdate):
    changes = body.model_dump(exclude_unset=True)
    author_ids = changes.pop("author_ids", None)
    if "title" in changes and changes["title"] is None:
        raise Conflict("A book must have a title.")
    _check_isbns(changes)
    with db.connection() as conn:
        if conn.execute("SELECT 1 FROM books WHERE book_id = %s FOR UPDATE", (book_id,)).fetchone() is None:
            raise NotFound("Book", book_id)
        _check_refs(conn, changes)
        db.update_row(conn, "books", "book_id", book_id, changes)
        if author_ids is not None:
            _set_authors(conn, book_id, author_ids)
        return queries.get_book(conn, book_id)


@router.delete("/books/{book_id}", status_code=204)
def delete_book(book_id: int):
    """Only a book with no copies and no reservations can be deleted (it has no history)."""
    with db.connection() as conn:
        if conn.execute("SELECT 1 FROM books WHERE book_id = %s", (book_id,)).fetchone() is None:
            raise NotFound("Book", book_id)
        if conn.execute("SELECT 1 FROM book_copies WHERE book_id = %s LIMIT 1", (book_id,)).fetchone():
            raise Conflict("This book has copies, so it can't be deleted.")
        if conn.execute("SELECT 1 FROM reservations WHERE book_id = %s LIMIT 1", (book_id,)).fetchone():
            raise Conflict("This book has reservations, so it can't be deleted.")
        conn.execute("DELETE FROM book_authors WHERE book_id = %s", (book_id,))
        conn.execute("DELETE FROM books WHERE book_id = %s", (book_id,))
    return Response(status_code=204)


# --- Copies --------------------------------------------------------------------

@router.get("/books/{book_id}/copies", response_model=list[Copy])
def list_book_copies(book_id: int):
    with db.connection() as conn:
        if conn.execute("SELECT 1 FROM books WHERE book_id = %s", (book_id,)).fetchone() is None:
            raise NotFound("Book", book_id)
        return conn.execute(f"SELECT {queries.COPY_COLUMNS} FROM book_copies WHERE book_id = %s ORDER BY copy_id",
                            (book_id,)).fetchall()


@router.post("/books/{book_id}/copies", response_model=CopyWithBook, status_code=201)
def add_copy(book_id: int, body: CopyIn):
    fields = body.model_dump()
    with db.connection() as conn:
        if conn.execute("SELECT 1 FROM books WHERE book_id = %s", (book_id,)).fetchone() is None:
            raise NotFound("Book", book_id)
        barcode = fields.pop("barcode")
        copy_id = conn.execute(
            """INSERT INTO book_copies (book_id, barcode, acquisition_date, condition, shelf_location, replacement_cost)
               VALUES (%(book_id)s, COALESCE(%(barcode)s, 'NEW-' || gen_random_uuid()), %(acquisition_date)s,
                       %(condition)s, %(shelf_location)s, %(replacement_cost)s)
               RETURNING copy_id""",
            {**fields, "book_id": book_id, "barcode": barcode},
        ).fetchone()["copy_id"]
        if barcode is None:
            # Same pattern as the sample data: copy 1 is LIB100001, copy 2 is LIB100002...
            conn.execute("UPDATE book_copies SET barcode = %s WHERE copy_id = %s", (f"LIB{100000 + copy_id}", copy_id))
        return queries.get_copy(conn, copy_id)


@router.get("/copies", response_model=Page[CopyWithBook])
def list_copies(
    barcode: str | None = Query(None, description="Exact barcode, e.g. LIB100001"),
    book_id: int | None = None,
    status: CopyStatus | None = None,
    paging: Paging = Depends(),
):
    cond, params = [], {}
    if barcode:
        cond.append("c.barcode = %(barcode)s")
        params["barcode"] = barcode.strip()
    if book_id is not None:
        cond.append("c.book_id = %(book_id)s")
        params["book_id"] = book_id
    if status:
        cond.append("c.copy_status = %(status)s")
        params["status"] = status
    select = """SELECT c.copy_id, c.book_id, c.barcode, c.acquisition_date, c.condition, c.shelf_location,
                       c.replacement_cost::float AS replacement_cost, c.copy_status, b.title,
                       (SELECT loan_id FROM loans l WHERE l.copy_id = c.copy_id
                          AND l.return_date IS NULL AND l.loan_status NOT IN ('Lost', 'Purchased')) AS current_loan_id,
                       (SELECT reservation_id FROM reservations r WHERE r.held_copy_id = c.copy_id
                          AND r.reservation_status = 'Ready for Pickup') AS held_for_reservation_id"""
    from_where = "FROM book_copies c JOIN books b ON b.book_id = c.book_id " + queries.where(cond)
    with db.connection() as conn:
        return queries.paged(conn, select, from_where, "c.copy_id", params, paging)


@router.get("/copies/{copy_id}", response_model=CopyWithBook)
def get_copy(copy_id: int):
    with db.connection() as conn:
        copy = queries.get_copy(conn, copy_id)
    if copy is None:
        raise NotFound("Copy", copy_id)
    return copy


@router.patch("/copies/{copy_id}", response_model=CopyWithBook)
def update_copy(copy_id: int, body: CopyUpdate):
    """Change a copy's details, or take it off / put it back on the shelf.

    copy_status can be set to Available, Damaged, In Repair or Lost, but not
    while the copy is On Loan (return it or mark the loan lost first) or
    Reserved (cancel the reservation first).
    """
    changes = body.model_dump(exclude_unset=True)
    if "barcode" in changes and changes["barcode"] is None:
        raise Conflict("A copy must have a barcode.")
    if "copy_status" in changes and changes["copy_status"] is None:
        raise Conflict("copy_status can't be empty.")
    with db.connection() as conn:
        copy = conn.execute("SELECT copy_status FROM book_copies WHERE copy_id = %s FOR UPDATE", (copy_id,)).fetchone()
        if copy is None:
            raise NotFound("Copy", copy_id)
        new_status = changes.get("copy_status")
        if new_status and new_status != copy["copy_status"] and copy["copy_status"] in ("On Loan", "Reserved"):
            raise Conflict(f"This copy is {copy['copy_status']}; finish that loan or reservation first.")
        db.update_row(conn, "book_copies", "copy_id", copy_id, changes)
        if new_status == "Available" and copy["copy_status"] != "Available":
            circulation.hold_copy_for_next_reservation(conn, copy_id)   # someone may be waiting for it
        return queries.get_copy(conn, copy_id)
