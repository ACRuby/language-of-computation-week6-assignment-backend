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
    hana = member(client, 95)   # $2.25 old fine + $5.75 so far on the overdue book she still has
    assert (hana["first_name"], hana["balance_due"], hana["overdue_loans"]) == ("Hana", 8.0, 1)
    emma = member(client, 27)
    assert (emma["first_name"], emma["last_name"], emma["member_status"]) == ("Emma", "Adams", "Expired")
    noah = member(client, 147)
    assert (noah["first_name"], noah["last_name"], noah["open_loans"]) == ("Noah", "Jackson", 5)
    assert noah["balance_due"] < 20 and noah["checkout_rule"] == "no limit"
    # Fee and overdue rules (section 7's table).
    isabella, jonah_m, liam, evelyn = member(client, 52), member(client, 43), member(client, 164), member(client, 250)
    assert (isabella["first_name"], isabella["last_name"]) == ("Isabella", "Carter")
    assert (isabella["balance_due"], isabella["open_loans"], isabella["overdue_loans"]) == (23.98, 2, 0)
    assert (jonah_m["first_name"], jonah_m["last_name"], jonah_m["balance_due"]) == ("Jonah", "Mitchell", 39.24)
    assert (liam["first_name"], liam["last_name"], liam["long_overdue_loans"]) == ("Liam", "Chen", 1)
    assert (evelyn["first_name"], evelyn["balance_due"], evelyn["open_loans"]) == ("Evelyn", 20.8, 0)

    # Section 7: copies on the shelf before the desk checks start.
    for barcode in ("LIB100001", "LIB100002", "LIB100003", "LIB100004", "LIB100005"):
        assert client.get("/copies", params={"barcode": barcode}).json()["items"][0]["copy_status"] == "Available"

    # Prompt 4: checkout desk, in the guide's order.
    r = checkout(client, 58, "LIB100002")
    assert r.status_code == 201 and r.json()["title"].startswith("Harry Potter and the Sorcerer's Stone")
    r = checkout(client, 90, "LIB100002")
    assert r.status_code == 409 and "On Loan" in r.json()["detail"]
    r = checkout(client, 259, "LIB100001")
    assert r.status_code == 409 and "Suspended" in r.json()["detail"]
    r = checkout(client, 147, "LIB100001")                      # 5 books out but owes under $20: no limit
    assert r.status_code == 201, r.text
    r = checkout(client, 58, "LIB100026")
    assert r.status_code == 409 and "Lost" in r.json()["detail"]
    r = checkout(client, 52, "LIB100003")
    assert r.status_code == 409 and "only one book at a time" in r.json()["detail"]
    r = checkout(client, 43, "LIB100003")
    assert r.status_code == 409 and "Pay it down to $25.00 or less" in r.json()["detail"]
    r = checkout(client, 164, "LIB100003")
    assert r.status_code == 409 and "days overdue" in r.json()["detail"]
    assert checkout(client, 250, "LIB100003").status_code == 201  # owes $20.80, nothing out: one is fine
    r = checkout(client, 250, "LIB100004")
    assert r.status_code == 409 and "only one book at a time" in r.json()["detail"]

    # Prompt 5: return desk.
    assert return_barcode(client, "LIB100002")["fine"] is None
    late = return_barcode(client, "LIB101263")
    assert late["loan"]["title"] == "Shutter Island" and late["fine"]["amount_assessed"] == 10.0
    # Supervisor override: Priya (3, a clerk) is refused; Daniel (2, a supervisor) with a reason works.
    shutter_fine = late["fine"]["fine_id"]
    r = client.post(f"/fines/{shutter_fine}/override", json={"staff_id": 3, "new_amount": 5, "reason": "Test"})
    assert r.status_code == 409 and "not an active supervisor" in r.json()["detail"]
    r = client.post(f"/fines/{shutter_fine}/override",
                    json={"staff_id": 2, "new_amount": 5, "reason": "Book drop was broken for a week"})
    assert r.status_code == 200 and r.json()["amount_assessed"] == 5.0
    log = client.get("/fee-overrides", params={"fine_id": shutter_fine}).json()["items"]
    assert (log[0]["staff_name"], log[0]["reason"]) == ("Daniel Reyes", "Book drop was broken for a week")
    held = return_barcode(client, "LIB101775")
    assert held["loan"]["title"] == "Dolores Claiborne" and held["hold"]["member_name"] == "Olivia Scott"

    # Long-overdue books: return and pay (member 245), or buy (member 114).
    assert member(client, 114)["balance_due"] == 10.0     # the fine has built up while the book was out
    very_late = return_barcode(client, "LIB115845")
    assert very_late["loan"]["member_id"] == 245 and very_late["fine"]["amount_assessed"] == 10.0
    r = checkout(client, 245, "LIB100004")
    assert r.status_code == 409 and "Its fines must be paid first" in r.json()["detail"]
    client.post(f"/fines/{very_late['fine']['fine_id']}/payments", json={"amount": 10})
    assert checkout(client, 245, "LIB100004").status_code == 201
    jonah_r = client.get("/loans", params={"member_id": 114}).json()["items"][0]
    assert (jonah_r["barcode"], jonah_r["title"]) == ("LIB103718", "The Dispossessed")
    bought = client.post(f"/loans/{jonah_r['loan_id']}/purchase")
    assert bought.status_code == 201 and bought.json()["purchase"]["price"] == 24.99
    assert member(client, 114)["balance_due"] == 24.99    # the $10.00 fine was wiped by buying the book
    r = checkout(client, 114, "LIB100005")
    assert r.status_code == 409 and "must be paid first" in r.json()["detail"]
    client.post(f"/purchases/{bought.json()['purchase']['purchase_id']}/payments", json={"amount": 24.99})
    assert checkout(client, 114, "LIB100005").status_code == 201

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
    for barcode, title, status in [("LIB101432", "The Plague", "Damaged"),
                                   ("LIB103718", "The Dispossessed", "Sold")]:
        copy = client.get("/copies", params={"barcode": barcode}).json()["items"][0]
        assert copy["title"].startswith(title) and copy["copy_status"] == status
    staff = {s["staff_id"]: (s["first_name"], s["last_name"], s["staff_status"]) for s in client.get("/staff").json()}
    assert staff[1] == ("Margaret", "Okafor", "Active") and staff[6] == ("Victor", "Salas", "Inactive")
    supervisors = sorted(s["staff_id"] for s in client.get("/staff").json() if s["is_supervisor"])
    assert supervisors == [1, 2]
