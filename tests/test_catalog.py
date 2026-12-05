"""Books, copies, authors, publishers, categories."""


def test_health_and_rules(client):
    assert client.get("/health").json() == {"status": "ok"}
    rules = client.get("/rules").json()
    assert rules["loan_days"] == 21 and rules["max_renewals"] == 2
    assert rules["fee_one_book_at"] == 20.0 and rules["fee_block_over"] == 25.0 and rules["long_overdue_days"] == 90
    assert rules["fine_per_day"] == 0.25 and rules["fine_cap"] == 10.0
    assert rules["today"] == "2026-11-02"


def test_create_book_with_authors_category_and_publisher(client, lib):
    a1 = lib.ok(client.post("/authors", json={"first_name": "Terry", "last_name": "Pratchett"}), 201)
    a2 = lib.ok(client.post("/authors", json={"first_name": "Neil", "last_name": "Gaiman"}), 201)
    cat = lib.ok(client.post("/categories", json={"category_name": "Fantasy"}), 201)
    pub = lib.ok(client.post("/publishers", json={"publisher_name": "Gollancz"}), 201)
    book = lib.ok(client.post("/books", json={
        "title": "Good Omens", "isbn": "0-552-13703-0", "publication_year": 1990,
        "category_id": cat["category_id"], "publisher_id": pub["publisher_id"],
        "author_ids": [a1["author_id"], a2["author_id"]]}), 201)
    assert book["isbn"] == "0552137030"                       # hyphens removed
    assert book["isbn13"] == "9780552137034"                  # derived, as the CSV loader does
    assert [a["name"] for a in book["authors"]] == ["Terry Pratchett", "Neil Gaiman"]
    assert book["category"]["category_name"] == "Fantasy"
    assert book["copies_total"] == 0 and book["copies"] == []
    assert lib.ok(client.get(f"/authors/{a1['author_id']}"))["books"][0]["title"] == "Good Omens"


def test_invalid_isbn_and_unknown_fields_are_refused(client):
    r = client.post("/books", json={"title": "X", "isbn": "0552137031"})   # wrong check digit
    assert r.status_code == 422 and "ISBN-10" in r.json()["detail"]
    r = client.post("/books", json={"titel": "typo"})
    assert r.status_code == 422 and isinstance(r.json()["detail"], list)


def test_duplicate_isbn_gives_a_friendly_409(client, lib):
    lib.book("A", isbn="0552137030")
    r = client.post("/books", json={"title": "B", "isbn": "0552137030"})
    assert r.status_code == 409
    assert r.json()["detail"] == "Another book already has this ISBN."


def test_search_filter_sort_and_pages(client, lib):
    author = lib.ok(client.post("/authors", json={"first_name": "Mary", "last_name": "Shelley"}), 201)
    lib.book("Frankenstein", author_ids=[author["author_id"]])
    lib.book("The Last Man", copies=0, author_ids=[author["author_id"]])
    for i in range(25):
        lib.book(f"Filler {i:02d}", copies=0)

    assert lib.ok(client.get("/books", params={"q": "franken"}))["total"] == 1
    assert lib.ok(client.get("/books", params={"q": "shelley"}))["total"] == 2      # by author name
    assert [b["title"] for b in lib.ok(client.get("/books", params={"available": True}))["items"]] == ["Frankenstein"]

    page1 = lib.ok(client.get("/books", params={"sort": "title", "page_size": 10}))
    assert page1["total"] == 27 and page1["pages"] == 3 and len(page1["items"]) == 10
    assert page1["items"][0]["title"] == "Filler 00"
    page3 = lib.ok(client.get("/books", params={"sort": "title", "page_size": 10, "page": 3}))
    assert [b["title"] for b in page3["items"]] == ["Filler 20", "Filler 21", "Filler 22", "Filler 23",
                                                   "Filler 24", "Frankenstein", "The Last Man"]
    assert client.get("/books", params={"page_size": 101}).status_code == 422


def test_update_and_delete_book(client, lib):
    book = lib.book("Draft", copies=0)
    updated = lib.ok(client.patch(f"/books/{book['book_id']}", json={"title": "Final", "page_count": 320}))
    assert updated["title"] == "Final" and updated["page_count"] == 320
    assert client.delete(f"/books/{book['book_id']}").status_code == 204
    assert client.get(f"/books/{book['book_id']}").status_code == 404

    with_copy = lib.book("Kept", copies=1)
    r = client.delete(f"/books/{with_copy['book_id']}")
    assert r.status_code == 409 and "copies" in r.json()["detail"]


def test_copies_barcodes_and_status_rules(client, lib):
    book = lib.book("Copied", copies=2)
    copies = book["copies"]
    assert [c["barcode"] for c in copies] == [f"LIB{100000 + c['copy_id']}" for c in copies]
    assert book["copies_available"] == 2

    r = client.post(f"/books/{book['book_id']}/copies", json={"barcode": copies[0]["barcode"]})
    assert r.status_code == 409 and r.json()["detail"] == "Another copy already has this barcode."

    found = lib.ok(client.get("/copies", params={"barcode": copies[0]["barcode"]}))
    assert found["total"] == 1 and found["items"][0]["title"] == "Copied"

    damaged = lib.ok(client.patch(f"/copies/{copies[0]['copy_id']}", json={"copy_status": "Damaged"}))
    assert damaged["copy_status"] == "Damaged"
    assert client.patch(f"/copies/{copies[0]['copy_id']}", json={"copy_status": "On Loan"}).status_code == 422

    member = lib.member()
    lib.checkout(member["member_id"], copies[1]["copy_id"])
    r = client.patch(f"/copies/{copies[1]['copy_id']}", json={"copy_status": "In Repair"})
    assert r.status_code == 409


def test_categories_and_publishers(client, lib):
    cat = lib.ok(client.post("/categories", json={"category_name": "Poetry"}), 201)
    assert client.post("/categories", json={"category_name": "Poetry"}).status_code == 409
    lib.book("Leaves of Grass", copies=0, category_id=cat["category_id"])
    listed = lib.ok(client.get("/categories"))
    assert listed[0]["category_name"] == "Poetry" and listed[0]["book_count"] == 1
    assert client.delete(f"/categories/{cat['category_id']}").status_code == 409
    pub = lib.ok(client.post("/publishers", json={"publisher_name": "Tiny Press"}), 201)
    assert client.delete(f"/publishers/{pub['publisher_id']}").status_code == 204


def test_missing_things_are_404(client):
    for path in ["/books/999", "/copies/999", "/authors/999", "/members/999", "/loans/999",
                 "/fines/999", "/reservations/999", "/staff/999", "/categories/999", "/publishers/999"]:
        r = client.get(path)
        assert r.status_code == 404, path
        assert "was not found" in r.json()["detail"]
