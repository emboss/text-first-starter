"""Token counts and the cost estimate, without a repository."""

import unittest

import helpers  # noqa: F401
from export_transcript import estimate_cost, load_pricing, sum_tokens, usage_by_message


def response(id_="m1", model="claude-opus-5-6", **usage):
    return {"type": "assistant", "message": {"id": id_, "model": model, "usage": usage}}


class CostTest(unittest.TestCase):
    def cost(self, *entries):
        cost, unknown = estimate_cost(usage_by_message(list(entries)), load_pricing())
        return {k: round(v, 6) for k, v in cost.items() if v}, unknown

    def test_a_response_split_over_several_lines_counts_once(self):
        usage = usage_by_message([response(output_tokens=8), response(output_tokens=500), response("m2", output_tokens=1)])
        self.assertEqual(sum_tokens(usage)["output"], 501)

    def test_locally_generated_messages_do_not_count(self):
        self.assertEqual(usage_by_message([response(model="<synthetic>", output_tokens=5)]), {})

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


if __name__ == "__main__":
    unittest.main()
