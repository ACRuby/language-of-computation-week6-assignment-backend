"""The walkthrough in FRONTEND_GUIDE.md section 6 (and the same checks in
STEPS_PERSON_A.md / STEPS_PERSON_B.md), replayed against the sample data.

The frontend classmate checks their screens against these exact examples
(member 58, barcode LIB100002...). If the sample data or a rule changes so an
example no longer behaves as the guide promises, this test fails.
"""
from app import db, seed
from tests.conftest import TODAY


def member(client, member_id):
    return client.get(f"/members/{member_id}").json()


def checkout(client, member_id, barcode):
    return client.post("/loans", json={"member_id": member_id, "barcode": barcode})


def return_barcode(client, barcode):
    copy = client.get("/copies", params={"barcode": barcode}).json()["items"][0]
    assert copy["current_loan_id"], f"{barcode} isn't checked out"
    r = client.post(f"/loans/{copy['current_loan_id']}/return")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_guide_walkthrough(client, lib):
    with db.connection() as conn:
        seed.seed(conn, today=TODAY)

    # Section 4 and prompt 1: the catalog.
    top = client.get("/books").json()["items"][0]
    assert top["title"].startswith("The Hunger Games")
    assert client.get("/books", params={"q": "harry potter"}).json()["total"] > 0

    # Prompt 2: book detail.
    hunger = client.get("/books/1").json()
    assert hunger["authors"][0]["name"] == "Suzanne Collins"
    assert [(c["barcode"], c["copy_status"]) for c in hunger["copies"]] == [("LIB100001", "Available")]

    # Prompt 3 and section 7: members.
    jonah = member(client, 58)
    assert (jonah["first_name"], jonah["last_name"], jonah["can_borrow"], jonah["open_loans"]) == ("Jonah", "Adams", True, 0)
    dorothy = member(client, 259)
    assert (dorothy["first_name"], dorothy["last_name"]) == ("Dorothy", "Allen")
    assert "Member status is Suspended." in dorothy["borrow_blockers"]
    hana = member(client, 95)
    assert (hana["first_name"], hana["balance_due"], hana["overdue_loans"]) == ("Hana", 2.25, 1)
    emma = member(client, 27)
    assert (emma["first_name"], emma["last_name"], emma["member_status"]) == ("Emma", "Adams", "Expired")
    noah = member(client, 147)
    assert (noah["first_name"], noah["last_name"], noah["open_loans"]) == ("Noah", "Jackson", 5)

    # Prompt 4: checkout desk, in the guide's order.
    r = checkout(client, 58, "LIB100002")
    assert r.status_code == 201 and r.json()["title"].startswith("Harry Potter and the Sorcerer's Stone")
    r = checkout(client, 90, "LIB100002")
    assert r.status_code == 409 and "On Loan" in r.json()["detail"]
    r = checkout(client, 259, "LIB100001")
    assert r.status_code == 409 and "Suspended" in r.json()["detail"]
    r = checkout(client, 147, "LIB100001")
    assert r.status_code == 409 and "5 books" in r.json()["detail"]
    r = checkout(client, 58, "LIB100026")
    assert r.status_code == 409 and "Lost" in r.json()["detail"]

    # Prompt 5: return desk.
    assert return_barcode(client, "LIB100002")["fine"] is None
    late = return_barcode(client, "LIB101263")
    assert late["loan"]["title"] == "Shutter Island" and late["fine"]["amount_assessed"] == 10.0
    held = return_barcode(client, "LIB101775")
    assert held["loan"]["title"] == "Dolores Claiborne" and held["hold"]["member_name"] == "Olivia Scott"

    # Prompt 6: overdue, hold shelf, dashboard.
    overdue = client.get("/loans", params={"status": "overdue"}).json()["total"]
    assert 65 <= overdue <= 85, overdue
    shelf = client.get("/reservations", params={"status": "Ready for Pickup", "page_size": 100}).json()["items"]
    zealot = next(r for r in shelf if r["held_copy_barcode"] == "LIB103346")
    assert zealot["title"].startswith("Zealot") and (zealot["member_id"], zealot["member_name"]) == (78, "Nora Thomas")
    r = checkout(client, 58, "LIB103346")
    assert r.status_code == 409 and "held for another member" in r.json()["detail"]
    assert checkout(client, 78, "LIB103346").status_code == 201
    stats = client.get("/stats").json()
    assert stats["books"] == 10000 and stats["members"] == 300

    # Section 6: the other copies and the staff.
    for barcode, title, status in [("LIB100003", "Twilight", "Available"),
                                   ("LIB101432", "The Plague", "Damaged")]:
        copy = client.get("/copies", params={"barcode": barcode}).json()["items"][0]
        assert copy["title"].startswith(title) and copy["copy_status"] == status
    staff = {s["staff_id"]: (s["first_name"], s["last_name"], s["staff_status"]) for s in client.get("/staff").json()}
    assert staff[1] == ("Margaret", "Okafor", "Active") and staff[6] == ("Victor", "Salas", "Inactive")
