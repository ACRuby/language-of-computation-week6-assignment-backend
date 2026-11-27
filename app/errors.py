"""Turn errors into clear JSON answers for the frontend.

Every error the API sends looks like {"detail": "a sentence a person can read"},
except FastAPI's own 422 input-validation errors, whose "detail" is a list
(see FRONTEND_GUIDE.md).

The database is the last line of defence: if a request slips past the API's
own checks and breaks a rule in schema.sql (a duplicate barcode, a missing
member), PostgreSQL refuses it and we translate its refusal here.
"""
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg import errors as pg

# Constraint name -> message. Names are PostgreSQL's defaults for schema.sql.
FRIENDLY = {
    "books_isbn_key": "Another book already has this ISBN.",
    "books_isbn13_key": "Another book already has this ISBN-13.",
    "books_goodreads_book_id_key": "Another book already has this Goodreads id.",
    "book_copies_barcode_key": "Another copy already has this barcode.",
    "categories_category_name_key": "A category with this name already exists.",
    "book_authors_book_id_author_order_key": "Two authors can't share the same position on a book.",
    "ux_loans_one_active_per_copy": "This copy is already checked out.",
    "ux_reservations_one_open_per_member_book": "This member already has an open reservation for this book.",
    "ux_fines_one_overdue_per_loan": "This loan already has an overdue fine.",
}


class NotFound(HTTPException):
    def __init__(self, what: str, ident: int | str):
        super().__init__(status_code=404, detail=f"{what} {ident} was not found.")


class Invalid(HTTPException):
    """A value is the right type but not acceptable, e.g. an ISBN with a wrong check digit (422)."""

    def __init__(self, detail: str):
        super().__init__(status_code=422, detail=detail)


class Conflict(HTTPException):
    """The request is well formed but breaks a library rule (409)."""

    def __init__(self, detail: str):
        super().__init__(status_code=409, detail=detail)


def _message(exc: pg.Error) -> str:
    diag = exc.diag
    if diag.constraint_name in FRIENDLY:
        return FRIENDLY[diag.constraint_name]
    return diag.message_primary or str(exc)


def register(app: FastAPI) -> None:
    @app.exception_handler(pg.UniqueViolation)
    async def unique(_: Request, exc: pg.UniqueViolation):
        return JSONResponse(status_code=409, content={"detail": _message(exc)})

    @app.exception_handler(pg.ForeignKeyViolation)
    async def foreign_key(_: Request, exc: pg.ForeignKeyViolation):
        detail = _message(exc)
        if "still referenced" in detail:
            detail = "This record still has history attached (for example loans or copies), so it can't be deleted."
        return JSONResponse(status_code=409, content={"detail": detail})

    @app.exception_handler(pg.CheckViolation)
    async def check(_: Request, exc: pg.CheckViolation):
        return JSONResponse(status_code=422, content={"detail": f"A value breaks a database rule: {_message(exc)}"})

    @app.exception_handler(pg.RaiseException)
    async def trigger(_: Request, exc: pg.RaiseException):
        return JSONResponse(status_code=409, content={"detail": _message(exc)})
