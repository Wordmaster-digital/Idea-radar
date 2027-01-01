import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import agent

SCHEMA = {"type": "object", "properties": {"items": {"type": "array"}}, "required": ["items"]}
SUCCESS = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 7,
           "structured_output": {"items": [1]}, "usage": {"input_tokens": 100, "output_tokens": 20}}


def completed(payload=None, *, stdout=None, stderr="", code=0):
    return subprocess.CompletedProcess([], code, json.dumps(payload) if stdout is None else stdout, stderr)


class Runner:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        if self.error:
            raise self.error
        return self.result


class AgentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.prompt = Path(folder.name) / "prompt.md"
        self.prompt.write_text("지시문 본문", encoding="utf-8")
        env = {"CLAUDE_BIN": "claude-test", "CLAUDE_CODE_OAUTH_TOKEN": "tok", "ANTHROPIC_API_KEY": "sk-x",
               "DISCORD_WEBHOOK_URL": "https://discord.com/api/webhooks/1/x"}
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, runner, **options):
        options.setdefault("max_turns", 5)
        return agent.run(self.prompt, {"a": 1}, SCHEMA, runner=runner, **options)

    def assert_error(self, runner, expected):
        with self.assertRaises(agent.AgentError) as caught:
            self.call(runner)
        self.assertIs(type(caught.exception), expected)

    def test_success_builds_bounded_command(self):
        runner = Runner(completed(SUCCESS))
        output, usage = self.call(runner, tools=("WebSearch", "WebFetch"), model="sonnet")
        self.assertEqual(output, {"items": [1]})
        self.assertEqual(usage["turns"], 7)
        command, options = runner.calls[0]
        self.assertEqual(command[:2], ["claude-test", "-p"])
        self.assertEqual(command[command.index("--tools") + 1], "WebSearch,WebFetch")
        self.assertEqual(command[command.index("--allowedTools") + 1], "WebSearch,WebFetch")
        self.assertEqual(command[command.index("--model") + 1], "sonnet")
        self.assertEqual(command[command.index("--max-turns") + 1], "5")
        self.assertIn("지시문 본문", command[command.index("--system-prompt") + 1])
        self.assertEqual(json.loads(command[command.index("--json-schema") + 1]), SCHEMA)
        self.assertEqual(json.loads(options["input"]), {"a": 1})
        self.assertEqual(options["env"]["CLAUDE_CODE_OAUTH_TOKEN"], "tok")
        self.assertNotIn("ANTHROPIC_API_KEY", options["env"])
        self.assertNotIn("DISCORD_WEBHOOK_URL", options["env"])

    def test_no_tools_disables_everything(self):
        runner = Runner(completed(SUCCESS))
        self.call(runner)
        command = runner.calls[0][0]
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertNotIn("--allowedTools", command)

    def test_disallowed_tool_rejected(self):
        with self.assertRaises(ValueError):
            self.call(Runner(completed(SUCCESS)), tools=("Bash",))

    def test_missing_token_is_auth_error(self):
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": ""}):
            self.assert_error(Runner(completed(SUCCESS)), agent.AuthError)

    def test_line_breaks_from_a_wrapped_terminal_are_removed(self):
        runner = Runner(completed(SUCCESS))
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-\r\noat01 -x\n"}):
            self.call(runner)
        self.assertEqual(runner.calls[0][1]["env"]["CLAUDE_CODE_OAUTH_TOKEN"], "sk-ant-oat01-x")

    def test_auth_error_says_when_the_token_looks_cut(self):
        rejected = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 401, "result": "x"}
        for token, expected in (("sk-ant-oat01-" + "A" * 95, "다시 발급"), ("sk-ant-oat01-" + "A" * 40, "잘렸거나")):
            with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": token}):
                with self.assertRaises(agent.AuthError) as caught:
                    self.call(Runner(completed(rejected, code=1)))
            self.assertIn(expected, str(caught.exception))
            self.assertNotIn("AAAA", str(caught.exception))

    def test_auth_error_carries_the_reason_without_the_token(self):
        secret = "sk-ant-oat01-" + "A" * 95
        rejected = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 401,
                    "result": f"API Error: 401 OAuth access token is invalid. {secret}"}
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": secret}):
            with self.assertRaises(agent.AuthError) as caught:
                self.call(Runner(completed(rejected, code=1)))
        self.assertIn("401 OAuth access token is invalid", str(caught.exception))
        self.assertNotIn("sk-ant", str(caught.exception))

    def test_a_run_that_stops_before_researching_is_an_error(self):
        with self.assertRaises(agent.AgentError) as caught:
            self.call(Runner(completed({**SUCCESS, "num_turns": 2})), min_turns=6)
        self.assertIn("조사를 마치지 않고", str(caught.exception))
        output, _ = self.call(Runner(completed(SUCCESS)), min_turns=6)
        self.assertEqual(output, {"items": [1]})

    def test_result_errors_are_classified(self):
        failed = {**SUCCESS, "is_error": True, "structured_output": None}
        cases = [({**failed, "api_error_status": 401}, agent.AuthError),
                 ({**failed, "api_error_status": 429}, agent.LimitError),
                 ({**failed, "result": "Claude AI usage limit reached"}, agent.LimitError),
                 ({"type": "result", "subtype": "error_max_turns", "is_error": True, "num_turns": 5}, agent.AgentError),
                 ({**SUCCESS, "structured_output": None}, agent.AgentError)]
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assert_error(Runner(completed(payload)), expected)

    def test_unparseable_output_uses_stderr_hints(self):
        self.assert_error(Runner(completed(stdout="", stderr="OAuth token has expired", code=1)), agent.AuthError)
        self.assert_error(Runner(completed(stdout="", stderr="boom", code=1)), agent.AgentError)

    def test_timeout_is_agent_error(self):
        self.assert_error(Runner(error=subprocess.TimeoutExpired("claude", 1)), agent.AgentError)
