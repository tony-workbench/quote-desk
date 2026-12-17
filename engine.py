"""Local quote ledger. All money values are USD cents after explicit half-up rounding."""

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def dec(s, places=2):
    s = str(s).strip()
    if not re.fullmatch(r"\d{1,8}(?:\.\d{1," + str(places) + "})?", s):
        raise ValueError("Check the number: " + s)
    return Decimal(s)


def cents(n):
    return int(n.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def money(n):
    return f"${n // 100}.{n % 100:02d}"


def calculate(items, discount, tax, paid):
    sub = sum(cents(q * p) for _, q, p in items)
    if dec(discount) > 100 or dec(tax) > 100:
        raise ValueError("Percent must be 0–100")
    off = cents(sub * dec(discount) / 100)
    fee = cents((sub - off) * dec(tax) / 100)
    total = sub - off + fee
    deposit = cents(dec(paid) * 100)
    if deposit > total:
        raise ValueError("Deposit exceeds total")
    return [sub, off, fee, total, deposit, total - deposit]


def parse(d):
    catalog = {}
    for row in d["catalog"].strip().splitlines():
        name, price = map(str.strip, row.split("|"))
        if not name or name.casefold() in catalog:
            raise ValueError("Duplicate or empty SKU")
        catalog[name.casefold()] = cents(dec(price) * 100)
    items = []
    unknown = []
    for line in re.split(r"[,;\n]|\band\b|，", d["request"].casefold()):
        line = re.sub(
            r"^(please |clean |i need |quote for |can you clean )+",
            "",
            line.strip().rstrip("?."),
        )
        line = re.sub(r"^(?:a|an) ", "1 ", line)
        line = re.sub(r"\s+(?:for )?\$[\d.]+$", "", line)
        if not line:
            continue
        m = re.fullmatch(
            r"(?:(\d+(?:\.\d+)?|one|two|three)(?:\s+x\s+|\s+|x\s*))?(.+)", line
        )
        q, name = m.groups()
        if name not in catalog:
            name = name.removesuffix("s")
        if name not in catalog or q is None:
            unknown.append(line)
            continue
        qty = dec({"one": 1, "two": 2, "three": 3}.get(q, q), 3)
        if not qty:
            raise ValueError("Quantity must be positive")
        items.append((name, qty, catalog[name]))
    if unknown or not items:
        raise ValueError(
            "Confirm quantity and exact service for: "
            + ", ".join(unknown or ["empty request"])
        )
    return items


def ledger(path, ident, action, snapshot, signer=""):
    with sqlite3.connect(path, timeout=20) as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS quotes(id TEXT PRIMARY KEY, payload TEXT, status TEXT, invoice TEXT UNIQUE)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS approvals(quote TEXT PRIMARY KEY,secret TEXT UNIQUE,name TEXT,accepted TEXT)"
        )
        c.execute("CREATE TABLE IF NOT EXISTS orders(job PRIMARY KEY,quote UNIQUE)")
        c.execute("BEGIN IMMEDIATE")
        c.execute(
            "INSERT OR IGNORE INTO approvals(quote,secret) VALUES(?,?)",
            (ident, uuid.uuid4().hex),
        )
        secret = c.execute(
            "SELECT secret FROM approvals WHERE quote=?", (ident,)
        ).fetchone()[0]
        created = c.execute(
            "INSERT OR IGNORE INTO quotes VALUES(?,?,'Draft',NULL)", (ident, snapshot)
        )
        payload, status, inv = c.execute(
            "SELECT payload,status,invoice FROM quotes WHERE id=?", (ident,)
        ).fetchone()
        if payload != snapshot:
            raise ValueError("Snapshot mismatch")
        job = json.loads(snapshot)["job"].strip().casefold()
        if created.rowcount:
            if action != "create":
                raise ValueError("Create the estimate first")
            previous = c.execute(
                "SELECT id,payload FROM quotes WHERE status='Draft' AND id<>?", (ident,)
            ).fetchall()
            for key, body in previous:
                if json.loads(body)["job"].strip().casefold() == job:
                    c.execute(
                        "UPDATE quotes SET status='Superseded' WHERE id=?", (key,)
                    )
        if status == "Superseded":
            raise ValueError(
                "Superseded estimate. Request the current version or use a new version number."
            )
        if action == "approve" and status == "Draft":
            c.execute("INSERT OR IGNORE INTO orders VALUES(?,?)", (job, ident))
            if (
                c.execute("SELECT quote FROM orders WHERE job=?", (job,)).fetchone()[0]
                != ident
            ):
                raise ValueError(
                    "Another version was approved. Create a separate change order."
                )
            status = "Approved"
            c.execute(
                "UPDATE approvals SET name=?,accepted=CURRENT_TIMESTAMP WHERE quote=?",
                (signer or "Recorded by operator", ident),
            )
        elif action == "approve" and status in {"Approved", "Completed", "Issued"}:
            recorded = c.execute(
                "SELECT name FROM approvals WHERE quote=?", (ident,)
            ).fetchone()[0]
            if recorded != (signer or "Recorded by operator"):
                raise ValueError("Previously signed by another person")
        elif action == "complete" and status == "Approved":
            status = "Completed"
        elif action == "issue" and status == "Completed":
            status = "Issued"
            inv = "INV-" + uuid.uuid4().hex[:12]
        elif action not in ("create", "view") and not (action == "issue" and inv):
            raise ValueError("Reload the current stage before continuing")
        c.execute(
            "UPDATE quotes SET status=?,invoice=? WHERE id=?", (status, inv, ident)
        )
        signature = c.execute(
            "SELECT name,accepted FROM approvals WHERE quote=?", (ident,)
        ).fetchone()
    return status, inv, secret, signature


def run(d, path="desk.sqlite"):
    items = parse(d)
    if not d["version"].strip():
        raise ValueError("Price list version required")
    if not d["client"].strip() or not d["job"].strip():
        raise ValueError("Job and customer required")
    if dec(d["paid"]) and not d["receipt"].strip():
        raise ValueError("Record the deposit receipt")
    sub, off, fee, total, paid, due = calculate(
        items, d["discount"], d["tax"], d["paid"]
    )
    snapshot = json.dumps(
        {k: v for k, v in d.items() if not k.startswith("_")}, sort_keys=True
    )
    ident = hashlib.sha256(snapshot.encode()).hexdigest()
    action = d.get("_action", "create")
    if action != "create" and d.get("_token") != ident:
        raise ValueError("Inputs changed. Review a new version.")
    expires = date.fromisoformat(d["expiry"])
    if action == "approve" and expires < date.today():
        raise ValueError("Expired. Issue a new quote.")
    status, inv, secret, signature = ledger(
        path, ident, action, snapshot, d.get("_signature", "")
    )
    buttons = {
        "Draft": {"approve": "Record customer approval"},
        "Approved": {"complete": "Mark work complete"},
        "Completed": {"issue": "Issue local invoice"},
    }.get(status, {})
    cards = [
        [
            "Bill to",
            d["client"]
            + " · "
            + d["job"]
            + " · "
            + d["version"]
            + " · valid through "
            + d["expiry"],
        ]
    ]
    cards += [
        [name.title(), f"{q} × {money(p)} = {money(cents(q * p))}"]
        for name, q, p in items
    ]
    cards += [
        [
            "Breakdown",
            f"Subtotal {money(sub)}\nDiscount −{money(off)}\nTax {money(fee)}\nTotal {money(total)}\nDeposit {money(paid)} · {d['receipt']}",
        ],
        ["Balance due", money(due)],
    ]
    if signature[0]:
        cards.append(["Approval", signature[0] + " · " + signature[1] + " UTC"])
    text = (
        (inv or "Quote " + ident[:10])
        + " · "
        + status
        + "\n"
        + "\n".join(k + " · " + v for k, v in cards)
    )
    return {
        "review": secret if status == "Draft" else "",
        "title": money(total),
        "summary": (inv or "Q-" + ident[:10]) + " · " + status,
        "cards": cards,
        "buttons": buttons,
        "token": ident,
        "files": {"statement.txt": text, "snapshot.json": snapshot},
    }
