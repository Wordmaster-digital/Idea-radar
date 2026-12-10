"""Discord webhook delivery: text, embeds and one attachment. Mentions off, message id required."""
import json
import re
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

LIMIT = 2000
AGENT = "IdeaRadarBot/2.0 (+https://github.com/Wordmaster-digital/Idea-radar)"


def _endpoint(webhook):
    p = urlsplit(webhook)
    if (p.scheme != "https" or p.username or p.password or p.port not in (None, 443)
            or p.hostname not in ("discord.com", "discordapp.com")
            or not re.fullmatch(r"/api/webhooks/\d+/[\w-]+", p.path)):
        raise RuntimeError("Discord 발송 주소 형식 오류")
    query = dict(parse_qsl(p.query))
    query["wait"] = "true"
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(query), ""))


def split(text, limit=1900):
    chunks, current = [], ""
    for line in text.splitlines():
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            chunks.append(current)
            current = line
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def _check_embeds(embeds):
    size = sum(len(e.get("title", "")) + len(e.get("description", "")) + len(e.get("footer", {}).get("text", ""))
               + sum(len(f["name"]) + len(f["value"]) for f in e.get("fields", [])) for e in embeds)
    if len(embeds) > 10 or size > 6000:
        raise ValueError("Discord 임베드 표시 제한 초과")


def send(webhook, content, *, attachment=None, embeds=None, username="Idea-radar", opener=urlopen):
    url = _endpoint(webhook)
    if len(content) > LIMIT:
        raise ValueError("Discord 메시지가 2,000자를 넘습니다")
    payload = {"username": username, "content": content, "allowed_mentions": {"parse": []}}
    if embeds:
        _check_embeds(embeds)
        payload["embeds"] = embeds
    if attachment:
        attachment = Path(attachment)
        payload["attachments"] = [{"id": 0, "filename": attachment.name}]
        boundary = "radar-" + uuid.uuid4().hex
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\n'
                f"Content-Type: application/json\r\n\r\n").encode()
        body += json.dumps(payload, ensure_ascii=False).encode() + b"\r\n"
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; '
                 f'filename="{attachment.name}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
        body += attachment.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        content_type = "multipart/form-data; boundary=" + boundary
    else:
        body = json.dumps(payload, ensure_ascii=False).encode()
        content_type = "application/json"
    request = Request(url, data=body, headers={"Content-Type": content_type, "User-Agent": AGENT}, method="POST")
    try:
        with opener(request, timeout=30) as response:
            result = json.load(response)
    except HTTPError as error:
        detail = ""
        try:
            code = json.loads(error.read(4096)).get("code")
            if isinstance(code, int) and not isinstance(code, bool):
                detail = f" · Discord 오류 코드 {code}"
        except Exception:
            pass
        raise RuntimeError(f"Discord 발송 오류: HTTP {error.code}{detail}") from None
    except Exception:
        raise RuntimeError("Discord 발송 실패 또는 수신 확인 불가. 로그 확인 후 재실행") from None
    message_id = result.get("id", "") if isinstance(result, dict) else ""
    if not str(message_id).isdigit():
        raise RuntimeError("Discord 메시지 ID를 받지 못했습니다")
    return str(message_id)
