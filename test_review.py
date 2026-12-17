import json
import tempfile
import unittest
from pathlib import Path

import engine


def sample():
    return {
        k: v for k, _, _, v, *_ in json.loads(Path("config.json").read_text())["fields"]
    }


class RegressionTests(unittest.TestCase):
    def test_superseded(self):
        with tempfile.TemporaryDirectory() as t:
            path = t + "/db"
            d = sample()
            old = engine.run(d, path)
            new = engine.run(dict(d, version="new"), path)
            for action in ("approve", "create"):
                with self.assertRaisesRegex(ValueError, "Superseded"):
                    engine.run(dict(d, _token=old["token"], _action=action), path)
            self.assertTrue(new["review"])

    def test_repeat_signature(self):
        with tempfile.TemporaryDirectory() as t:
            path = t + "/db"
            d = sample()
            d.update(
                _token=engine.run(d, path)["token"],
                _action="approve",
                _signature="Mina",
            )
            self.assertEqual(
                engine.run(d, path)["summary"], engine.run(d, path)["summary"]
            )
            with self.assertRaises(ValueError):
                engine.run(dict(d, _signature="Other"), path)

    def test_x_prefix(self):
        data = {"catalog": "Xray|25\nRay|40", "request": "1 Xray"}
        self.assertEqual(engine.parse(data)[0][2], 2500)
        with self.assertRaises(ValueError):
            engine.parse(dict(data, request="oneray"))
