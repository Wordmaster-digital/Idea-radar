import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from common import discord

HOOK = "https://discord.com/api/webhooks/123/abc-DEF"


class Recorder:
    def __init__(self, reply=b'{"id": "987"}', error=None):
        self.reply, self.error, self.requests = reply, error, []

    def __call__(self, request, timeout=0):
        self.requests.append(request)
        if self.error:
            raise self.error
        return io.BytesIO(self.reply)


class DiscordTests(unittest.TestCase):
    def test_rejects_non_discord_url(self):
        with self.assertRaises(RuntimeError):
            discord.send("https://evil.example/api/webhooks/1/x", "hi", opener=Recorder())

    def test_json_message_blocks_mentions_and_waits(self):
        opener = Recorder()
        self.assertEqual(discord.send(HOOK, "@everyone 안녕", opener=opener), "987")
        request = opener.requests[0]
        self.assertIn("wait=true", request.full_url)
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["allowed_mentions"], {"parse": []})
        self.assertEqual(body["content"], "@everyone 안녕")

    def test_attachment_uses_multipart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.pdf"
            path.write_bytes(b"%PDF-1.4 test")
            opener = Recorder()
            discord.send(HOOK, "본문", attachment=path, embeds=[{"title": "t"}], opener=opener)
        request = opener.requests[0]
        self.assertTrue(request.get_header("Content-type").startswith("multipart/form-data"))
        self.assertIn(b'filename="report.pdf"', request.data)
        self.assertIn(b'"embeds"', request.data)

    def test_missing_message_id_fails(self):
        with self.assertRaises(RuntimeError):
            discord.send(HOOK, "x", opener=Recorder(reply=b"{}"))

    def test_http_error_hides_webhook(self):
        error = urllib.error.HTTPError(HOOK, 404, "no", {}, io.BytesIO(b'{"code": 10015}'))
        with self.assertRaises(RuntimeError) as caught:
            discord.send(HOOK, "x", opener=Recorder(error=error))
        self.assertNotIn("webhooks", str(caught.exception))
        self.assertIn("10015", str(caught.exception))

    def test_too_long_content_is_rejected(self):
        with self.assertRaises(ValueError):
            discord.send(HOOK, "가" * 2001, opener=Recorder())

    def test_split_keeps_lines_under_limit(self):
        lines = ["줄 %d " % n + "가" * 100 for n in range(40)]
        chunks = discord.split("\n".join(lines))
        self.assertTrue(all(len(chunk) <= 1900 for chunk in chunks))
        self.assertEqual("\n".join(chunks), "\n".join(lines))
