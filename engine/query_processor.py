"""Translate natural language to a bounded set of chart operations."""
import json
import pandas as pd


def load_csv(source):
    try:
        frame = pd.read_csv(source)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Check CSV encoding, headers and row lengths.") from exc
    if frame.empty:
        raise ValueError("Supply a header and at least one data row.")
    return frame


class LogicEngine:
    def __init__(self, df):
        self.df = df
        self.columns = list(df.columns)
        self.dtypes = df.dtypes.astype(str).to_dict()

    def get_prompt(self, query):
        return f"""Return a JSON object only. Choose existing columns from {json.dumps(self.dtypes)}.
For ambiguous or unsupported questions return an error field asking for clarification.
Required fields: operation (raw, top, sum, mean or count), chart_type (bar, line,
scatter, pie or histogram), x (group or x column), y (numeric measure, null for
histogram, "count" for count), title. For top, include integer limit from 1 to 100.
Histogram requires raw. Example for total revenue by region:
{{"operation":"sum","chart_type":"bar","x":"region","y":"revenue","title":"Revenue by region"}}
User question: {json.dumps(query)}"""

    def process_query(self, query, gemini_client):
        if not query.strip():
            return {"error": "Please enter a question."}
        try:
            raw = gemini_client(self.get_prompt(query))
            plan = json.loads(raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```'))
            if isinstance(plan, dict) and isinstance(plan.get("error"), str):
                return {"error": plan["error"]}
            self.validate(plan)
            return plan
        except (AttributeError, ValueError, TypeError) as exc:
            return {"error": f"Unable to interpret chart request: {exc}"}

    def validate(self, plan):
        if not isinstance(plan, dict) or "pandas_code" in plan:
            raise ValueError("Expected a chart specification.")
        op, chart = plan.get("operation"), plan.get("chart_type")
        x, y = plan.get("x"), plan.get("y")
        if op not in ("raw", "top", "sum", "mean", "count") or chart not in ("bar", "pie", "line", "scatter", "histogram"):
            raise ValueError("Unsupported operation or chart.")
        if not isinstance(x, str) or x not in self.columns:
            raise ValueError("Select an existing x column.")
        if chart == "histogram":
            if op != "raw" or y is not None:
                raise ValueError("Histograms use one raw column.")
        elif op == "count":
            if y != "count" or x == y:
                raise ValueError("Use count as the measure and a different grouping column.")
        elif not isinstance(y, str) or y == x or y not in self.columns or not pd.api.types.is_numeric_dtype(self.df[y]):
            raise ValueError("Select a separate numeric measure.")
        if op == "top" and (type(plan.get("limit")) is not int or not 1 <= plan["limit"] <= 100):
            raise ValueError("Choose a limit between 1 and 100.")

    def execute_logic(self, plan):
        self.validate(plan)
        op, x, y = plan["operation"], plan["x"], plan.get("y")
        if op == "raw":
            return self.df.copy()
        if op == "top":
            return self.df.nlargest(plan["limit"], y)
        groups = self.df.groupby(x, dropna=False, sort=False)
        if op == "count":
            return groups.size().reset_index(name="count")
        return groups[y].agg(op).reset_index()
