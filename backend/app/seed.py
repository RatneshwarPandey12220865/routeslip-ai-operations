"""Demo data for two fictional companies. Past runs are produced by the real engine with the
offline model, then spread over the last weeks so that lists and charts have a history."""

import random
from datetime import timedelta

from sqlalchemy import select, update

from app import services, worker
from app.config import get_settings
from app.db import system_session, tenant_session
from app.engine.runner import advance
from app.llm import get_llm
from app.models import Approval, Record, Run, StepAttempt, Tenant, User, Workflow, now
from app.security import hash_password
from app.templates import load_templates

PASSWORD = "routeslip-demo"
PEOPLE = {
    "northline": [
        ("Asha Menon", "asha@northline.example", "admin"),
        ("Vikram Rao", "vikram@northline.example", "approver"),
        ("Neha Kulkarni", "neha@northline.example", "operator"),
        ("Tomas Reyes", "tomas@northline.example", "viewer"),
    ],
    "harbour": [("Imran Shaikh", "imran@harbour.example", "admin")],
}
TENANTS = {"northline": "Northline Supplies", "harbour": "Harbour Foods"}

EMPLOYEES = {
    "E-204": ("Divya Nair", "Procurement", 12),
    "E-219": ("Arjun Patel", "Logistics", 3),
    "E-233": ("Meera Joshi", "Finance", 9),
    "E-240": ("Kabir Singh", "Logistics", 15),
}
VENDORS = {
    "V-1042": ("Kaveri Paper Mills", "accounts@kaveripaper.example", "active"),
    "V-1077": ("Sundar Packaging", "billing@sundarpack.example", "active"),
    "V-1090": ("Orbit Couriers", "ar@orbitcouriers.example", "on hold"),
}
ORDERS = {"PO-7781": 118400, "PO-7790": 45250, "PO-7794": 96000, "PO-7802": 20800}
CUSTOMERS = {
    "ritu@bluepeak.example": ("Bluepeak Outdoors", "Bluepeak Outdoors Pvt Ltd", "29ABCDE1234F1Z5"),
    "ops@marigold.example": ("Marigold Stores", "Marigold Retail LLP", "27PQRSX9876L1Z2"),
}
QUOTES = {
    "Q-518": ("ritu@bluepeak.example", 84000, "120 insulated bottles", "2026-02-20"),
    "Q-524": ("ops@marigold.example", 31500, "shelf labels and holders", "2026-02-26"),
}


def _records():
    for key, (name, team, left) in EMPLOYEES.items():
        email = f"{name.split()[0].lower()}@northline.example"
        data = {"name": name, "team": team, "email": email, "status": "active"}
        yield Record(collection="employees", key=key, data={**data, "leave_balance": left})
    for key, (name, email, status) in VENDORS.items():
        yield Record(
            collection="vendors", key=key, data={"name": name, "email": email, "status": status}
        )
    for key, amount in ORDERS.items():
        yield Record(
            collection="purchase_orders", key=key, data={"amount": amount, "status": "open"}
        )
    for key, (name, legal, number) in CUSTOMERS.items():
        data = {"name": name, "legal_name": legal, "registration": number, "verified": False}
        yield Record(collection="customers", key=key, data=data)
    for key, (customer, amount, items, contacted) in QUOTES.items():
        data = {"customer": customer, "amount": amount, "items": items, "status": "open"}
        yield Record(collection="quotes", key=key, data={**data, "last_contact": contacted})


def _invoice(number: str, vendor: str, order: str, total: str) -> dict:
    sender = VENDORS[vendor][1] if vendor in VENDORS else "ar@unknown.example"
    text = (
        f"TAX INVOICE\n\nInvoice number: {number}\nVendor code: {vendor}\nPO number: {order}\n"
        f"Total due: INR {total}\nDue date: 30 April 2026"
    )
    return {"sender": sender, "document": text}


def _support(customer: str, subject: str, message: str) -> dict:
    return {"customer": customer, "subject": subject, "message": message}


def _leave(employee: str, start: str, days: int, note: str = "") -> dict:
    return {"employee_id": employee, "start": start, "days": days, "note": note}


# (workflow, input, what the approver does: approve, leave waiting, or a rejection note)
HISTORY = [
    ("invoice_processing", _invoice("KPM-2207", "V-1042", "PO-7794", "92,000.00"), "approve"),
    ("customer_support", _support("ops@marigold.example", "Where is order 8841?", "The shipment was due on Friday and tracking has not moved."), "approve"),
    ("leave_request", _leave("E-240", "2026-03-02", 2), "approve"),
    ("invoice_processing", _invoice("SP-0881", "V-1077", "PO-7790", "45,250.00"), "approve"),
    ("invoice_processing", _invoice("SP-0881", "V-1077", "PO-7790", "45,250.00"), "This is the invoice we booked last week."),
    ("follow_up", {"quote": "Q-524"}, "approve"),
    ("customer_support", _support("ritu@bluepeak.example", "Login error", "I get an error after the password reset."), "approve"),
    ("document_verification", {"customer": "ops@marigold.example", "document": "Legal name: Marigold Retail LLP\nRegistration number: 27PQRSX9876L1Z2\nValid until: 31 March 2028"}, "approve"),
    ("leave_request", _leave("E-219", "2026-03-16", 5, "Moving house."), "Only 3 days are left. Please split the request."),
    ("invoice_processing", _invoice("OC-311", "V-9999", "PO-7802", "18,900.00"), "approve"),
    ("customer_support", _support("ops@marigold.example", "Refund for damaged labels", "Half the labels arrived damaged. Please refund the payment."), "approve"),
    ("invoice_processing", _invoice("OC-317", "V-1090", "PO-7802", "24,300.00"), "wait"),
    ("leave_request", _leave("E-204", "2026-04-06", 4, "My sister's wedding in Pune."), "wait"),
    ("customer_support", _support("ritu@bluepeak.example", "Charged twice for March", "My card was charged twice for the March invoice. Please refund the second payment."), "wait"),
]  # fmt: skip


def _history(tenant_id: str, starter_id: str, approver_id: str) -> None:
    dice = random.Random(7)  # noqa: S311  (demo timings, not security)
    for position, (key, given, decision) in enumerate(HISTORY):
        with tenant_session(tenant_id) as db:
            starter = db.get(User, starter_id)
            workflow = db.scalar(select(Workflow).where(Workflow.key == key))
            run = services.start_run(
                db, workflow, given, actor=starter.email, started_by=starter.id
            )
            approval = db.scalar(
                select(Approval).where(Approval.run_id == run.id, Approval.status == "pending")
            )
            if approval and decision != "wait":
                approve = decision == "approve"
                services.decide(
                    db,
                    approval,
                    db.get(User, approver_id),
                    approve=approve,
                    note="" if approve else decision,
                    draft=None,
                )
            db.expire_all()
            age = timedelta(days=(len(HISTORY) - 1 - position) * 1.9, minutes=dice.randint(20, 300))
            _shift(db, run.id, age)
            db.commit()


def _shift(db, run_id: str, age: timedelta) -> None:
    run = db.get(Run, run_id)
    created = run.created_at - age
    finished = run.finished_at - age if run.finished_at else None
    db.execute(update(Run).where(Run.id == run_id).values(created_at=created, finished_at=finished))
    for row in db.scalars(select(StepAttempt).where(StepAttempt.run_id == run_id)):
        row.started_at -= age
    for row in db.scalars(select(Approval).where(Approval.run_id == run_id)):
        row.created_at -= age
        row.decided_at = row.decided_at - age if row.decided_at else None


def seed() -> bool:
    if get_settings().environment == "production":
        raise SystemExit("The demo data has a public password, so it is not for production")
    with system_session() as db:
        if db.scalar(select(Tenant.id).limit(1)):
            return False
        password = hash_password(PASSWORD)
        for slug, name in TENANTS.items():
            db.add(Tenant(id=slug, name=name, slug=slug, monthly_budget_usd=25.0))
            db.flush()
            for person, email, role in PEOPLE[slug]:
                db.add(
                    User(
                        tenant_id=slug, name=person, email=email, role=role, password_hash=password
                    )
                )
            for template in load_templates():
                db.add(Workflow(tenant_id=slug, updated_at=now(), **template))
        db.commit()
        ids = {user.email: user.id for user in db.scalars(select(User))}
    with tenant_session("northline") as db:
        db.add_all(_records())
        db.commit()

    get_llm()  # load the model client now, so the first run's timing does not include it
    # Run in this process, whatever queue the server uses, so the history exists on return.
    original, services.dispatch = worker.dispatch, advance
    try:
        _history("northline", ids["neha@northline.example"], ids["vikram@northline.example"])
    finally:
        services.dispatch = original
    return True


if __name__ == "__main__":
    print("Demo data added" if seed() else "The database already has data, nothing changed")
