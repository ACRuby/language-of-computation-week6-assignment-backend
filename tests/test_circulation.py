"""Members, loans, fines and reservations: the library's lending rules."""


def test_new_member_with_membership_can_borrow(client, lib):
    member = lib.member()
    assert member["can_borrow"] is True and member["borrow_blockers"] == []
    m = member["current_membership"]
    assert m["membership_type"] == "Adult" and m["fee_paid"] == 25.0
    assert m["start_date"] == "2026-11-02" and m["expiration_date"] == "2027-11-01"


def test_who_cannot_borrow(client, lib):
    no_membership = lib.member(membership=None)
    assert no_membership["can_borrow"] is False
    assert no_membership["borrow_blockers"] == ["Member has no membership covering today."]

    suspended = lib.member("Sus", "Pended")
    suspended = lib.ok(client.patch(f"/members/{suspended['member_id']}", json={"member_status": "Suspended"}))
    assert suspended["borrow_blockers"] == ["Member status is Suspended."]

    book = lib.book()
    r = client.post("/loans", json={"member_id": suspended["member_id"], "copy_id": book["copies"][0]["copy_id"]})
    assert r.status_code == 409 and r.json()["detail"] == "Member can't borrow: Member status is Suspended."


def test_checkout_and_on_time_return(client, lib):
    member, book, desk = lib.member(), lib.book(), lib.staff()
    copy_id = book["copies"][0]["copy_id"]
    loan = lib.ok(client.post("/loans", json={"member_id": member["member_id"], "copy_id": copy_id,
                                             "staff_id": desk["staff_id"]}), 201)
    assert loan["due_date"] == "2026-11-23" and loan["loan_status"] == "Checked Out"
    assert lib.ok(client.get(f"/copies/{copy_id}"))["copy_status"] == "On Loan"
    assert lib.ok(client.get(f"/copies/{copy_id}"))["current_loan_id"] == loan["loan_id"]

    other = lib.member("Bea", "Second")
    r = client.post("/loans", json={"member_id": other["member_id"], "copy_id": copy_id})
    assert r.status_code == 409 and "On Loan" in r.json()["detail"]

    result = lib.ok(client.post(f"/loans/{loan['loan_id']}/return", json={"staff_id": desk["staff_id"]}))
    assert result["loan"]["loan_status"] == "Returned" and result["fine"] is None and result["hold"] is None
    assert lib.ok(client.get(f"/copies/{copy_id}"))["copy_status"] == "Available"
    assert client.post(f"/loans/{loan['loan_id']}/return").status_code == 409


def test_checkout_by_barcode(client, lib):
    member, book = lib.member(), lib.book()
    loan = lib.ok(client.post("/loans", json={"member_id": member["member_id"],
                                             "barcode": book["copies"][0]["barcode"]}), 201)
    assert loan["copy_id"] == book["copies"][0]["copy_id"]
    assert client.post("/loans", json={"member_id": member["member_id"]}).status_code == 422


def test_five_books_at_most(client, lib):
    member = lib.member()
    for i in range(5):
        lib.checkout(member["member_id"], lib.book(f"B{i}")["copies"][0]["copy_id"])
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": lib.book("B6")["copies"][0]["copy_id"]})
    assert r.status_code == 409 and "5 books" in r.json()["detail"]


def test_overdue_is_worked_out_from_today(client, lib, travel):
    member, book = lib.member(), lib.book()
    loan = lib.checkout(member["member_id"], book["copies"][0]["copy_id"])
    travel(25)                                                  # due 2026-11-23, now 2026-11-27
    again = lib.ok(client.get(f"/loans/{loan['loan_id']}"))
    assert again["loan_status"] == "Overdue" and again["days_overdue"] == 4
    assert lib.ok(client.get("/loans", params={"status": "overdue"}))["total"] == 1
    detail = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert detail["overdue_loans"] == 1 and detail["open_loans"] == 1
    assert lib.ok(client.get("/stats"))["overdue_loans"] == 1


def test_late_return_charges_quarter_a_day_capped_at_ten(client, lib, travel):
    member = lib.member()
    short = lib.checkout(member["member_id"], lib.book("Short")["copies"][0]["copy_id"])
    long = lib.checkout(member["member_id"], lib.book("Long")["copies"][0]["copy_id"])
    travel(21 + 6)                                              # 6 days late
    fine = lib.ok(client.post(f"/loans/{short['loan_id']}/return"))["fine"]
    assert fine["fine_type"] == "Overdue" and fine["amount_assessed"] == 1.5 and fine["outstanding"] == 1.5
    travel(100)                                                 # 106 days late -> capped
    fine = lib.ok(client.post(f"/loans/{long['loan_id']}/return"))["fine"]
    assert fine["amount_assessed"] == 10.0
    assert lib.ok(client.get(f"/members/{member['member_id']}"))["balance_due"] == 11.5


def test_renewals(client, lib):
    member, book = lib.member(), lib.book()
    loan = lib.checkout(member["member_id"], book["copies"][0]["copy_id"])
    first = lib.ok(client.post(f"/loans/{loan['loan_id']}/renew"))
    assert first["due_date"] == "2026-12-14" and first["renewal_count"] == 1
    lib.ok(client.post(f"/loans/{loan['loan_id']}/renew"))
    r = client.post(f"/loans/{loan['loan_id']}/renew")
    assert r.status_code == 409 and "2 times" in r.json()["detail"]


def test_no_renewal_when_someone_is_waiting(client, lib):
    reader, waiter, book = lib.member(), lib.member("Wai", "Ting"), lib.book()
    loan = lib.checkout(reader["member_id"], book["copies"][0]["copy_id"])
    lib.ok(client.post("/reservations", json={"member_id": waiter["member_id"], "book_id": book["book_id"]}), 201)
    r = client.post(f"/loans/{loan['loan_id']}/renew")
    assert r.status_code == 409 and "waiting" in r.json()["detail"]


def test_lost_book_charges_replacement_cost(client, lib):
    member, book = lib.member(), lib.book(cost=18.5)
    copy_id = book["copies"][0]["copy_id"]
    loan = lib.checkout(member["member_id"], copy_id)
    result = lib.ok(client.post(f"/loans/{loan['loan_id']}/lost"))
    assert result["loan"]["loan_status"] == "Lost"
    assert result["fine"]["fine_type"] == "Lost Book" and result["fine"]["amount_assessed"] == 18.5
    assert lib.ok(client.get(f"/copies/{copy_id}"))["copy_status"] == "Lost"
    assert lib.ok(client.get(f"/members/{member['member_id']}"))["open_loans"] == 0


def test_paying_and_waiving_fines(client, lib, travel):
    member = lib.member()
    loan = lib.checkout(member["member_id"], lib.book()["copies"][0]["copy_id"])
    travel(21 + 10)
    fine = lib.ok(client.post(f"/loans/{loan['loan_id']}/return"))["fine"]   # 2.50
    part = lib.ok(client.post(f"/fines/{fine['fine_id']}/payments", json={"amount": 1}))
    assert part["payment_status"] == "Partially Paid" and part["outstanding"] == 1.5
    r = client.post(f"/fines/{fine['fine_id']}/payments", json={"amount": 2})
    assert r.status_code == 409 and "1.50" in r.json()["detail"]
    assert client.post(f"/fines/{fine['fine_id']}/payments", json={"amount": 0.333}).status_code == 422
    paid = lib.ok(client.post(f"/fines/{fine['fine_id']}/payments", json={"amount": 1.5}))
    assert paid["payment_status"] == "Paid" and paid["outstanding"] == 0 and paid["payment_date"] == "2026-12-03"
    assert client.post(f"/fines/{fine['fine_id']}/waive").status_code == 409

    damage = lib.ok(client.post("/fines", json={"loan_id": loan["loan_id"], "fine_type": "Damaged Book",
                                               "amount_assessed": 7.25}), 201)
    waived = lib.ok(client.post(f"/fines/{damage['fine_id']}/waive"))
    assert waived["payment_status"] == "Waived" and waived["outstanding"] == 0
    assert lib.ok(client.get("/fines", params={"member_id": member["member_id"]}))["total"] == 2
    assert lib.ok(client.get("/fines", params={"unpaid_only": True}))["total"] == 0


def test_reservation_queue_hold_and_pickup(client, lib):
    reader, first, second = lib.member("Rea", "Der"), lib.member("Fir", "St"), lib.member("Sec", "Ond")
    book = lib.book()
    copy_id = book["copies"][0]["copy_id"]
    loan = lib.checkout(reader["member_id"], copy_id)

    r1 = lib.ok(client.post("/reservations", json={"member_id": first["member_id"], "book_id": book["book_id"]}), 201)
    r2 = lib.ok(client.post("/reservations", json={"member_id": second["member_id"], "book_id": book["book_id"]}), 201)
    assert (r1["reservation_status"], r1["queue_position"]) == ("Waiting", 1)
    assert (r2["reservation_status"], r2["queue_position"]) == ("Waiting", 2)
    dup = client.post("/reservations", json={"member_id": first["member_id"], "book_id": book["book_id"]})
    assert dup.status_code == 409
    assert lib.ok(client.get(f"/books/{book['book_id']}"))["waiting_reservations"] == 2

    # The book comes back: it is held for the first person in line.
    hold = lib.ok(client.post(f"/loans/{loan['loan_id']}/return"))["hold"]
    assert hold["reservation_id"] == r1["reservation_id"] and hold["reservation_status"] == "Ready for Pickup"
    assert hold["held_copy_id"] == copy_id and hold["expiration_date"] == "2026-11-09"
    assert lib.ok(client.get(f"/copies/{copy_id}"))["copy_status"] == "Reserved"
    assert lib.ok(client.get(f"/reservations/{r2['reservation_id']}"))["queue_position"] == 1

    # Someone else can't take it; the person it is held for can.
    r = client.post("/loans", json={"member_id": second["member_id"], "copy_id": copy_id})
    assert r.status_code == 409 and "held for another member" in r.json()["detail"]
    lib.checkout(first["member_id"], copy_id)
    assert lib.ok(client.get(f"/reservations/{r1['reservation_id']}"))["reservation_status"] == "Fulfilled"


def test_reserving_an_available_book_holds_a_copy_at_once(client, lib):
    member, book = lib.member(), lib.book()
    res = lib.ok(client.post("/reservations", json={"member_id": member["member_id"], "book_id": book["book_id"]}), 201)
    assert res["reservation_status"] == "Ready for Pickup" and res["held_copy_barcode"] == book["copies"][0]["barcode"]
    assert res["queue_position"] is None


def test_cancelling_a_hold_passes_the_copy_on(client, lib):
    first, second, book = lib.member("A", "One"), lib.member("B", "Two"), lib.book()
    copy_id = book["copies"][0]["copy_id"]
    held = lib.ok(client.post("/reservations", json={"member_id": first["member_id"], "book_id": book["book_id"]}), 201)
    waiting = lib.ok(client.post("/reservations", json={"member_id": second["member_id"], "book_id": book["book_id"]}), 201)
    assert waiting["reservation_status"] == "Waiting"

    cancelled = lib.ok(client.post(f"/reservations/{held['reservation_id']}/cancel"))
    assert cancelled["reservation_status"] == "Cancelled"
    moved = lib.ok(client.get(f"/reservations/{waiting['reservation_id']}"))
    assert moved["reservation_status"] == "Ready for Pickup" and moved["held_copy_id"] == copy_id

    lib.ok(client.post(f"/reservations/{waiting['reservation_id']}/cancel"))
    assert lib.ok(client.get(f"/copies/{copy_id}"))["copy_status"] == "Available"
    assert client.post(f"/reservations/{waiting['reservation_id']}/cancel").status_code == 409


def test_uncollected_holds_expire(client, lib, travel):
    member, book = lib.member(), lib.book()
    res = lib.ok(client.post("/reservations", json={"member_id": member["member_id"], "book_id": book["book_id"]}), 201)
    travel(7)
    assert lib.ok(client.post("/reservations/expire"))["expired"] == 0     # last pickup day
    travel(1)
    result = lib.ok(client.post("/reservations/expire"))
    assert result["expired"] == 1 and result["reservations"][0]["reservation_id"] == res["reservation_id"]
    assert lib.ok(client.get(f"/copies/{book['copies'][0]['copy_id']}"))["copy_status"] == "Available"


def test_memberships_renew_and_lapse(client, lib, travel):
    member = lib.member()
    travel(366)
    lapsed = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert lapsed["can_borrow"] is False and lapsed["current_membership"] is None
    renewed = lib.ok(client.post(f"/members/{member['member_id']}/memberships",
                                 json={"membership_type": "Senior"}), 201)
    assert renewed["fee_paid"] == 10.0 and renewed["membership_status"] == "Active"
    assert lib.ok(client.get(f"/members/{member['member_id']}"))["can_borrow"] is True
    assert len(lib.ok(client.get(f"/members/{member['member_id']}/memberships"))) == 2


def test_inactive_staff_cannot_work_the_desk(client, lib):
    desk = lib.staff()
    lib.ok(client.patch(f"/staff/{desk['staff_id']}", json={"staff_status": "Inactive"}))
    member, book = lib.member(), lib.book()
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": book["copies"][0]["copy_id"],
                                    "staff_id": desk["staff_id"]})
    assert r.status_code == 409 and "Inactive" in r.json()["detail"]
    assert lib.ok(client.get("/staff", params={"status": "Active"})) == []
