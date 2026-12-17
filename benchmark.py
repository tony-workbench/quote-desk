import json
import random
import tempfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from fractions import Fraction as F

from engine import calculate, parse, run


def main():
    rng = random.Random(88)

    def half(x):
        return int(x + F(1, 2))

    for i in range(10000):
        lines = [
            (rng.randint(1, 99999), rng.randint(1, 30000)) for _ in range(1 + i % 6)
        ]
        discount, tax = rng.randrange(10001), rng.randrange(3000)
        sub = sum(half(F(q * p, 1000)) for q, p in lines)
        off = half(F(sub * discount, 10000))
        fee = half(F((sub - off) * tax, 10000))
        total = sub - off + fee
        paid = rng.randint(0, total)
        assert calculate(
            [("row", Decimal(q) / 1000, p) for q, p in lines],
            Decimal(discount) / 100,
            Decimal(tax) / 100,
            Decimal(paid) / 100,
        ) == [sub, off, fee, total, paid, total - paid]
    for i in range(240):
        p = 45 + i // 20
        request = (
            f"{i + 1} rooms and 1 oven"
            if i % 20 < 10
            else (
                "room"
                if i % 20 < 15
                else ("2 windows" if i % 2 else "1 room with 50% off")
            )
        )
        try:
            lines = parse({"catalog": f"Room|{p}\nOven|21.38", "request": request})
        except ValueError:
            assert i % 20 >= 10
        else:
            assert i % 20 < 10 and lines == [
                ("room", i + 1, p * 100),
                ("oven", 1, 2138),
            ]
    assert parse({"catalog": "Room|45", "request": "1 room for $1"})[0][2] == 4500
    with tempfile.TemporaryDirectory() as t:
        d = {
            "job": "1",
            "client": "Mina",
            "request": "two rooms and 1 oven",
            "catalog": "Room|45\nOven|21.38",
            "discount": "10",
            "tax": "8.25",
            "paid": "30",
            "receipt": "D",
            "expiry": "2099-01-01",
            "version": "3",
        }

        def call(action):
            return run(dict(d, _action=action), t + "/test.db")

        q = call("create")
        assert q["title"] == "$108.51" and q["cards"][-1][1] == "$78.51"
        d["_token"] = q["token"]
        call("approve")
        call("complete")
        with ThreadPoolExecutor(20) as pool:
            invoices = list(pool.map(call, ["issue"] * 20))
        assert (
            len({r["summary"] for r in invoices}) == 1
            and call("issue")["summary"] == invoices[0]["summary"]
        )
        old = d.copy()
        d.update(catalog="Room|50\nOven|21.38", version="4")
        assert call("create")["title"] != "$108.51"
        try:
            call("approve")
        except ValueError:
            pass
        else:
            raise AssertionError("Wrong version")
        d = old
        assert call("view")["title"] == "$108.51"
    print(
        json.dumps(
            {
                "requests": 240,
                "computed": 120,
                "clarify": 120,
                "amount_checks": 10000,
                "wrong_cents": 0,
                "parallel_issue": 20,
                "invoices": 1,
            }
        )
    )


if __name__ == "__main__":
    main()
