import unittest
from pathlib import Path

from opportunity_radar import schema

PROMPT = Path(schema.__file__).with_name("prompt.md").read_text(encoding="utf-8")


def objects(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for value in node.values():
            yield from objects(value)
    elif isinstance(node, list):
        for value in node:
            yield from objects(value)


class SchemaTests(unittest.TestCase):
    def test_every_object_is_closed_and_fully_required(self):
        for node in objects(schema.OUTPUT):
            self.assertEqual(sorted(node["required"]), sorted(node["properties"]))
            self.assertIs(node["additionalProperties"], False)

    def test_bucket_enum_matches_constants(self):
        posting = schema.OUTPUT["properties"]["postings"]["items"]
        self.assertEqual(posting["properties"]["bucket"]["enum"], list(schema.BUCKETS))
        self.assertEqual(posting["properties"]["kind"]["enum"], list(schema.KINDS))

    def test_prompt_states_the_rules(self):
        for word in schema.BUCKETS + schema.KINDS + ("인턴, 일자리, 아르바이트", "우대", "already_sent", "중국어(번체) 필수", "evidence_quote"):
            self.assertIn(word, PROMPT)
