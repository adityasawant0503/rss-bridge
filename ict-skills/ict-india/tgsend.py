"""Send Quant Lab's Telegram outbox through a bot. Standard library only, so the same file runs here or in a GitHub
Actions job of the private research repo.

    python3 tgsend.py OUTBOX.jsonl SENT.txt

Needs TELEGRAM_BOT_TOKEN (from @BotFather) and TELEGRAM_CHAT_ID (the chat the bot posts to) in the environment.
Without them it prints what it would send and exits 0. Each message is sent once: its id is added to SENT.txt.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://api.telegram.org/bot%s/sendMessage"


def pending(outbox, sent_path):
    sent = set()
    if os.path.exists(sent_path):
        with open(sent_path) as f:
            sent = {line.strip() for line in f if line.strip()}
    out = []
    if os.path.exists(outbox):
        with open(outbox) as f:
            for line in f:
                line = line.strip()
                if line:
                    m = json.loads(line)
                    if m["id"] not in sent:
                        out.append(m)
    return out


def post(token, chat, text, opener=urllib.request.urlopen):
    body = json.dumps({"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
                       "protect_content": True}).encode()    # no forwarding or saving in Telegram's apps
    req = urllib.request.Request(API % token, data=body, headers={"Content-Type": "application/json"})
    with opener(req, timeout=30) as r:
        return json.load(r).get("ok", False)


def send(outbox, sent_path, token=None, chat=None, opener=urllib.request.urlopen, out=print):
    token = token if token is not None else os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = chat if chat is not None else os.environ.get("TELEGRAM_CHAT_ID", "")
    todo = pending(outbox, sent_path)
    if not todo:
        out("telegram: nothing new to send")
        return 0
    if not (token and chat):
        out("telegram: %d message(s) waiting; set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to send them" % len(todo))
        return 0
    done = 0
    for m in todo:
        try:
            ok = post(token, chat, m["text"], opener)
        except (urllib.error.URLError, OSError, ValueError) as e:
            out("telegram: stopped at %s: %s" % (m["id"], e))
            break
        if not ok:
            out("telegram: Telegram refused %s" % m["id"])
            break
        with open(sent_path, "a") as f:
            f.write(m["id"] + "\n")
        done += 1
        time.sleep(1.1)     # stay under Telegram's one-message-a-second limit for a chat
    out("telegram: sent %d of %d" % (done, len(todo)))
    return done


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    send(sys.argv[1], sys.argv[2])
