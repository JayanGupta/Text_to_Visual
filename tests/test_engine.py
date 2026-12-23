import json
import unittest
from io import StringIO
from engine.query_processor import LogicEngine, load_csv


class Charts(unittest.TestCase):
    def setUp(self):
        self.engine = LogicEngine(load_csv("examples/sales.csv"))
        self.plan = dict(operation="sum", chart_type="bar", x="region", y="revenue")

    def test_total(self):
        plan = self.engine.process_query("Revenue by region", lambda _: json.dumps(self.plan))
        self.assertEqual(self.engine.execute_logic(plan).revenue.tolist(), [36, 30, 9])

    def test_other_operations(self):
        run = self.engine.execute_logic
        self.assertEqual(run(dict(self.plan, operation="top", limit=2)).revenue.tolist(), [30, 24])
        self.assertEqual(run(dict(self.plan, operation="count", y="count"))["count"].tolist(), [2, 1, 1])
        self.assertEqual(run(dict(self.plan, operation="mean")).revenue.tolist(), [18, 30, 9])
        self.assertEqual(len(run(dict(operation="raw", chart_type="histogram", x="revenue"))), 4)

    def test_ambiguous(self):
        self.assertEqual(self.engine.process_query("best?", lambda _: '{"error":"Which metric?"}'), {"error":"Which metric?"})

    def test_malformed_csv(self):
        for text in ("", "x,y\n", "x,y\n1,2\n3,4,5"):
            with self.assertRaises(ValueError):
                load_csv(StringIO(text))

    def test_invalid_plans(self):
        for change in (dict(y="profit"), dict(x="age"), dict(pandas_code="unused"),
                       dict(operation="top", limit=-1), dict(operation="other")):
            with self.assertRaises(ValueError):
                self.engine.execute_logic(self.plan | change)
        self.assertIn("error", self.engine.process_query("Revenue", lambda _: "invalid"))

    def test_no_data_rows_in_prompt(self):
        self.assertNotIn("North", self.engine.get_prompt("Revenue by region"))
