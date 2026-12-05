"""Members, loans, fines and reservations: the library's lending rules."""


def test_new_member_with_membership_can_borrow(client, lib):
    member = lib.member()
    assert member["can_borrow"] is True and member["borrow_blockers"] == []
    m = member["current_membership"]
    assert m["membership_type"] == "Adult" and "fee_paid" not in m          # a public library: free
    assert m["start_date"] == "2026-11-02" and m["expiration_date"] == "2027-11-01"
    assert "membership_fees" not in client.get("/rules").json()


def test_who_cannot_borrow(client, lib):
    no_membership = lib.member(membership=None)
    assert no_membership["can_borrow"] is False
    assert no_membership["borrow_blockers"] == ["Member has no membership covering today."]

    suspended = lib.member("Sus", "Pended")
    suspended = lib.ok(client.patch(f"/members/{suspended['member_id']}", json={"member_status": "Suspended"}))
    assert suspended["borrow_blockers"] == ["Member status is Suspended."]

    book = lib.book()
    r = client.post("/loans", json={"member_id": suspended["member_id"], "copy_id": book["copies"][0]["copy_id"]})
    assert r.status_code == 409 and r.json()["detail"] == "Member can't check out: Member status is Suspended."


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


def fine(client, lib, loan_id, amount):
    """Charge a hand-made fine, to put a member's fee balance where a test needs it."""
    return lib.ok(client.post("/fines", json={"loan_id": loan_id, "fine_type": "Other", "amount_assessed": amount}), 201)


def test_under_20_dollars_no_limit_on_books(client, lib):
    member = lib.member()
    for i in range(7):
        lib.checkout(member["member_id"], lib.book(f"B{i}")["copies"][0]["copy_id"])
    detail = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert detail["open_loans"] == 7 and detail["checkout_rule"] == "no limit" and detail["can_borrow"] is True


def test_20_to_25_dollars_one_book_at_a_time(client, lib):
    member = lib.member()
    first = lib.checkout(member["member_id"], lib.book("First")["copies"][0]["copy_id"])
    fine(client, lib, first["loan_id"], 20)                                    # balance exactly $20.00
    detail = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert detail["checkout_rule"] == "one book at a time" and detail["can_borrow"] is False
    second = lib.book("Second")["copies"][0]["copy_id"]
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": second})
    assert r.status_code == 409 and "only one book at a time" in r.json()["detail"]
    lib.ok(client.post(f"/loans/{first['loan_id']}/return"))                 # back on time: no new fine
    lib.checkout(member["member_id"], second)                                  # nothing out now: allowed
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": lib.book("Third")["copies"][0]["copy_id"]})
    assert r.status_code == 409 and "Return the book already out first" in r.json()["detail"]


def test_over_25_dollars_blocks_until_paid_down(client, lib):
    member = lib.member()
    loan = lib.checkout(member["member_id"], lib.book("Owed")["copies"][0]["copy_id"])
    lib.ok(client.post(f"/loans/{loan['loan_id']}/return"))
    big = fine(client, lib, loan["loan_id"], 25.01)
    detail = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert detail["balance_due"] == 25.01 and detail["checkout_rule"] == "blocked" and detail["can_borrow"] is False
    copy_id = lib.book("Wanted")["copies"][0]["copy_id"]
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": copy_id})
    assert r.status_code == 409 and "Pay it down to $25.00 or less" in r.json()["detail"]
    lib.ok(client.post(f"/fines/{big['fine_id']}/payments", json={"amount": 0.01}))   # exactly $25.00: allowed
    assert lib.ok(client.get(f"/members/{member['member_id']}"))["checkout_rule"] == "one book at a time"
    lib.checkout(member["member_id"], copy_id)


def test_90_days_overdue_blocks_until_returned_and_fines_paid(client, lib, travel):
    member = lib.member()
    old = lib.checkout(member["member_id"], lib.book("Forgotten")["copies"][0]["copy_id"])
    travel(21 + 89)
    assert lib.ok(client.get(f"/members/{member['member_id']}"))["can_borrow"] is True       # 89 days: fine
    travel(1)                                                                               # 90 days overdue
    detail = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert detail["long_overdue_loans"] == 1 and detail["can_borrow"] is False
    assert lib.ok(client.get("/loans", params={"status": "long_overdue"}))["total"] == 1
    other = lib.book("Next")["copies"][0]["copy_id"]
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": other})
    assert r.status_code == 409 and "90 days overdue" in r.json()["detail"]

    returned = lib.ok(client.post(f"/loans/{old['loan_id']}/return"))                      # $10 fine (the cap)
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": other})
    assert r.status_code == 409 and "Its fines must be paid first" in r.json()["detail"]   # even though $10 < $20
    lib.ok(client.post(f"/fines/{returned['fine']['fine_id']}/payments", json={"amount": 10}))
    lib.checkout(member["member_id"], other)


def test_overdue_fines_grow_daily_while_the_book_is_out(client, lib, travel):
    member = lib.member()
    loan = lib.checkout(member["member_id"], lib.book("Late")["copies"][0]["copy_id"])
    travel(21 + 4)                                                           # 4 days late, still out
    detail = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert detail["balance_due"] == 1.0                                      # counted before any return
    fine = lib.ok(client.get("/fines", params={"member_id": member["member_id"]}))["items"][0]
    assert (fine["fine_type"], fine["amount_assessed"], fine["fine_date"]) == ("Overdue", 1.0, "2026-11-24")
    lib.ok(client.post(f"/fines/{fine['fine_id']}/payments", json={"amount": 1}))
    travel(1)                                                                # one more day: it grows again
    again = lib.ok(client.get(f"/fines/{fine['fine_id']}"))
    assert again["amount_assessed"] == 1.25 and again["payment_status"] == "Partially Paid"
    travel(100)
    assert lib.ok(client.get(f"/fines/{fine['fine_id']}"))["amount_assessed"] == 10.0   # never past the cap
    returned = lib.ok(client.post(f"/loans/{loan['loan_id']}/return"))
    assert returned["fine"]["fine_id"] == fine["fine_id"] and returned["fine"]["amount_assessed"] == 10.0
    assert lib.ok(client.get("/fines", params={"member_id": member["member_id"]}))["total"] == 1   # still one fine


def test_supervisor_override_needs_a_supervisor_and_a_reason(client, lib, travel):
    member = lib.member()
    lib.checkout(member["member_id"], lib.book("Late")["copies"][0]["copy_id"])
    travel(21 + 20)                                                          # $5.00 so far
    fine = lib.ok(client.get("/fines", params={"member_id": member["member_id"]}))["items"][0]
    clerk, boss = lib.staff(), lib.supervisor()
    r = client.post(f"/fines/{fine['fine_id']}/override",
                    json={"staff_id": clerk["staff_id"], "new_amount": 2, "reason": "Asked nicely"})
    assert r.status_code == 409 and "not an active supervisor" in r.json()["detail"]
    r = client.post(f"/fines/{fine['fine_id']}/override",
                    json={"staff_id": boss["staff_id"], "new_amount": 2, "reason": "   "})
    assert r.status_code == 422 and "reason" in r.json()["detail"]
    changed = lib.ok(client.post(f"/fines/{fine['fine_id']}/override", json={
        "staff_id": boss["staff_id"], "new_amount": 2, "reason": "Member was in hospital for two weeks"}))
    assert changed["amount_assessed"] == 2.0 and changed["overridden"] is True
    travel(5)                                                                # an overridden fine stops growing
    assert lib.ok(client.get(f"/fines/{fine['fine_id']}"))["amount_assessed"] == 2.0
    log = lib.ok(client.get("/fee-overrides", params={"member_id": member["member_id"]}))["items"]
    assert len(log) == 1 and log[0]["staff_name"] == "Sue Pervisor"
    assert (log[0]["action"], log[0]["old_amount"], log[0]["new_amount"]) == ("Changed amount", 5.0, 2.0)
    assert log[0]["reason"] == "Member was in hospital for two weeks"


def test_buying_a_90_day_overdue_book(client, lib, travel):
    member = lib.member()
    book = lib.book("Keeper", cost=18.5)
    copy_id = book["copies"][0]["copy_id"]
    loan = lib.checkout(member["member_id"], copy_id)
    travel(21 + 89)
    r = client.post(f"/loans/{loan['loan_id']}/purchase")
    assert r.status_code == 409 and "90 or more days overdue" in r.json()["detail"]
    travel(1)
    bought = lib.ok(client.post(f"/loans/{loan['loan_id']}/purchase", json={"pay_now": 8.5}), 201)
    assert bought["loan"]["loan_status"] == "Purchased"
    assert bought["purchase"]["price"] == 18.5 and bought["purchase"]["outstanding"] == 10.0
    assert bought["purchase"]["payment_status"] == "Partially Paid"
    assert lib.ok(client.get(f"/copies/{copy_id}"))["copy_status"] == "Sold"
    assert client.post(f"/loans/{loan['loan_id']}/return").status_code == 409

    detail = lib.ok(client.get(f"/members/{member['member_id']}"))
    assert detail["open_loans"] == 0 and detail["balance_due"] == 10.0 and detail["can_borrow"] is False
    r = client.post("/loans", json={"member_id": member["member_id"], "copy_id": lib.book("Next")["copies"][0]["copy_id"]})
    assert r.status_code == 409 and "must be paid first" in r.json()["detail"]
    paid = lib.ok(client.post(f"/purchases/{bought['purchase']['purchase_id']}/payments", json={"amount": 10}))
    assert paid["payment_status"] == "Paid"
    assert lib.ok(client.get(f"/members/{member['member_id']}"))["can_borrow"] is True
    assert lib.ok(client.get(f"/members/{member['member_id']}/purchases"))["total"] == 1
    assert client.post("/loans", json={"member_id": member["member_id"], "copy_id": copy_id}).status_code == 409  # Sold
    # The $10.00 overdue fine that had built up was wiped by the purchase, and the wipe is on record.
    wiped = lib.ok(client.get("/fines", params={"member_id": member["member_id"]}))["items"][0]
    assert (wiped["amount_assessed"], wiped["payment_status"], wiped["outstanding"]) == (10.0, "Waived", 0)
    log = lib.ok(client.get("/fee-overrides", params={"member_id": member["member_id"]}))["items"]
    assert [x["action"] for x in log] == ["Wiped: book purchased"] and log[0]["staff_id"] is None
    # A supervisor can change a purchase price too, but not below what was paid.
    boss = lib.supervisor()
    r = client.post(f"/purchases/{bought['purchase']['purchase_id']}/override",
                    json={"staff_id": boss["staff_id"], "new_amount": 5, "reason": "Discount"})
    assert r.status_code == 409 and "no refunds" in r.json()["detail"]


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
    boss = lib.supervisor()
    why = {"staff_id": boss["staff_id"], "reason": "Test"}
    assert client.post(f"/fines/{fine['fine_id']}/waive", json=why).status_code == 409   # already Paid

    damage = lib.ok(client.post("/fines", json={"loan_id": loan["loan_id"], "fine_type": "Damaged Book",
                                               "amount_assessed": 7.25}), 201)
    waived = lib.ok(client.post(f"/fines/{damage['fine_id']}/waive",
                                json={"staff_id": boss["staff_id"], "reason": "Page was already torn when lent"}))
    assert waived["payment_status"] == "Waived" and waived["outstanding"] == 0 and waived["overridden"] is True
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
    assert renewed["membership_status"] == "Active" and "fee_paid" not in renewed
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
