import unittest
from pathlib import Path

from project_radar import schema


def objects(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for value in node.values():
            yield from objects(value)


class SchemaTests(unittest.TestCase):
    def test_every_object_is_closed_and_fully_required(self):
        found = list(objects(schema.OUTPUT))
        self.assertEqual(len(found), 4)
        for node in found:
            self.assertIs(node["additionalProperties"], False)
            self.assertEqual(set(node["required"]), set(node["properties"]))

    def test_rules_have_korean_names_and_three_answers(self):
        rules = schema.OPPORTUNITY["properties"]["rules"]["properties"]
        self.assertEqual(set(rules), set(schema.RULES))
        self.assertTrue(all(rule["enum"] == ["yes", "no", "unknown"] for rule in rules.values()))

    def test_buckets_add_caution_to_the_tiers(self):
        self.assertEqual(schema.BUCKETS, ("ready", "improve", "remix", "caution"))

    def test_prompt_explains_every_choice(self):
        prompt = Path(schema.__file__).with_name("prompt.md").read_text(encoding="utf-8")
        for word in (*schema.TIERS, *schema.RULES, *schema.OPPORTUNITY["required"], *schema.PLAN["required"]):
            if word not in ("title", "organizer", "category", "source_site"):
                self.assertIn(f"`{word}`", prompt)
