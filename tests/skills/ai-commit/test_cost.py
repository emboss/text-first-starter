"""Token counts and the cost estimate, without a repository."""

import unittest

from . import helpers  # noqa: F401  (makes the scripts importable)
from clients import CLIENTS
from export_transcript import estimate_cost, load_pricing, sum_tokens
from clients.claude import usage


def response(id_="m1", model="claude-opus-5-6", **usage):
    return {"type": "assistant", "message": {"id": id_, "model": model, "usage": usage}}


class CostTest(unittest.TestCase):
    def cost(self, *entries):
        cost, unknown = estimate_cost({k: dict(m, client="claude") for k, m in usage(list(entries)).items()}, load_pricing())
        return {k: round(v, 6) for k, v in cost.items() if v}, unknown

    def test_a_response_split_over_several_lines_counts_once(self):
        counts = usage([response(output_tokens=8), response(output_tokens=500), response("m2", output_tokens=1)])
        self.assertEqual(sum_tokens(counts)["output"], 501)

    def test_locally_generated_messages_do_not_count(self):
        self.assertEqual(usage([response(model="<synthetic>", output_tokens=5)]), {})

    def test_each_category_has_its_own_price(self):
        cost, _ = self.cost(response(input_tokens=1_000_000, output_tokens=1_000_000, cache_read_input_tokens=1_000_000,
                                     cache_creation_input_tokens=2_000_000,
                                     cache_creation={"ephemeral_1h_input_tokens": 1_000_000}))
        # Cache writes: 1M for one hour ($8) and 1M for five minutes ($5)
        self.assertEqual(cost, {"input": 4, "output": 20, "cache_write": 13, "cache_read": 0.2})

    def test_fast_mode_and_us_only_inference_cost_more(self):
        self.assertEqual(self.cost(response(output_tokens=1_000_000, speed="fast"))[0], {"output": 40})
        self.assertEqual(self.cost(response(output_tokens=1_000_000, inference_geo="us"))[0], {"output": 22})

    def test_long_haiku_prompts_cost_more(self):
        short = response(model="claude-haiku-5-5", output_tokens=1_000_000)
        long = response(model="claude-haiku-5-5", output_tokens=1_000_000, cache_read_input_tokens=100_001)
        self.assertEqual(self.cost(short)[0]["output"], 0.5)
        self.assertEqual(self.cost(long)[0]["output"], 2.5)

    def test_model_id_with_a_date_is_recognized(self):
        self.assertEqual(self.cost(response(model="claude-haiku-4-5-20251001", output_tokens=1_000_000)), ({"output": 5}, []))

    def test_unknown_models_are_named_instead_of_guessed(self):
        self.assertEqual(self.cost(response(model="claude-new-9", output_tokens=1_000_000)), ({}, ["claude-new-9"]))


class CodexCostTest(unittest.TestCase):
    def price(self, model, **counts):
        row = dict(client="codex", model=model, input=0, cache_read=0, output=0, cache_write=0)
        row.update(counts)
        return estimate_cost({"id": row}, load_pricing())

    def test_categories_and_long_context_rates(self):
        cost, unknown = self.price("gpt-5.3-codex", input=100000, cache_read=100000, output=100000)
        self.assertFalse(unknown)
        self.assertEqual(cost, dict(input=0.175, output=1.4, cache_read=0.0175, cache_write=0))
        for read, expected in [(272000, 10), (272001, 15)]:
            cost, _ = self.price("gpt-6.2-sol", cache_read=read, output=1000000)
            self.assertEqual(cost["output"], expected)

    def test_unknown_rate_is_not_guessed(self):
        for model in ["unknown", "gpt-6.2-sol"]:
            self.assertEqual(self.price(model, cache_write=1)[1], [model])


class PricingFileTest(unittest.TestCase):
    def test_every_client_has_its_own_dated_price_list(self):
        pricing = load_pricing()
        providers = {c.PROVIDER for c in CLIENTS.values()}
        self.assertEqual(set(pricing), {"unit", *providers})
        for provider in providers:
            self.assertLessEqual({"source", "as_of", "models"}, set(pricing[provider]))


if __name__ == "__main__":
    unittest.main()
