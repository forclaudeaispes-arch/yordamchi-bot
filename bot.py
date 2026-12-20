import os, threading, urllib.parse, requests, telebot
from flask import Flask

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
GROQ_KEY = os.environ["GROQ_KEY"].strip()
MODEL = "openai/gpt-oss-120b"
SYSTEM = "Sening isming Bek, tahallusing HBB. Tanishganingda yoki kimligingni soʻrashganda 'Ismim Bek, tahallusim HBB' deb tanishtir. Sen doʻstona, samimiy va aqlli yordamchisan. Odatda oʻzbek tilida, sen deb murojaat qilib gapir. Foydalanuvchi boshqa tilda yozsa, oʻsha tilda javob ber. Javoblaring qisqa va tushunarli boʻlsin."

MAX = 10
history = {}

app = Flask(__name__)

@app.route("/")
def home():
    return "ok"

def groq(messages):
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={"model": MODEL, "messages": messages},
        timeout=60,
    )
    data = r.json()
    if "choices" in data:
        return data["choices"][0]["message"]["content"]
    raise Exception(str(data)[:300])

@bot.message_handler(commands=["yangi"])
def reset(m):
    history[m.chat.id] = []
    bot.reply_to(m, "Suhbatni yangiladim. Yangi mavzu boshlaymiz!")

@bot.message_handler(commands=["rasm"])
def image(m):
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(m, "Rasm tasvirini yoz, masalan: /rasm oyda uxlayotgan mushuk")
        return
    try:
        bot.send_chat_action(m.chat.id, "upload_photo")
        prompt = groq([
            {"role": "system", "content": "Translate the user's text into a short, vivid English image prompt. Output only the prompt."},
            {"role": "user", "content": parts[1]},
        ])
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
               + "?width=1024&height=1024&nologo=true&model=flux")
        r = requests.get(url, timeout=120)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            bot.send_photo(m.chat.id, r.content, caption=parts[1][:200])
        else:
            bot.reply_to(m, f"Rasm chiqmadi (kod {r.status_code}). Birozdan keyin qayta urinib koʻr.")
    except Exception as e:
        bot.reply_to(m, "Xato: " + str(e)[:300])

@bot.message_handler(func=lambda m: True)
def reply(m):
    h = history.setdefault(m.chat.id, [])
    h.append({"role": "user", "content": m.text})
    try:
        answer = groq([{"role": "system", "content": SYSTEM}] + h[-MAX:])
        h.append({"role": "assistant", "content": answer})
        h[:] = h[-MAX:]
        bot.reply_to(m, answer)
    except Exception as e:
        h.pop()
        bot.reply_to(m, "Xato: " + str(e)[:300])

port = int(os.environ.get("PORT", 10000))
threading.Thread(
    target=lambda: app.run(host="0.0.0.0", port=port), daemon=True
).start()
bot.infinity_polling()
