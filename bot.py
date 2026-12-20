import os, threading, requests, telebot
from flask import Flask

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
GROQ_KEY = os.environ["GROQ_KEY"].strip()
SYSTEM = "Sening isming Bek, tahallusing HBB. Tanishganingda yoki kimligingni soʻrashganda 'Ismim Bek, tahallusim HBB' deb tanishtir. Sen doʻstona, samimiy va aqlli yordamchisan. Odatda oʻzbek tilida, sen deb murojaat qilib gapir. Foydalanuvchi boshqa tilda yozsa, oʻsha tilda javob ber. Javoblaring qisqa va tushunarli boʻlsin."

MAX = 10
history = {}

app = Flask(__name__)

@app.route("/")
def home():
    return "ok"

@bot.message_handler(commands=["yangi"])
def reset(m):
    history[m.chat.id] = []
    bot.reply_to(m, "Suhbatni yangiladim. Yangi mavzu boshlaymiz!")

@bot.message_handler(func=lambda m: True)
def reply(m):
    h = history.setdefault(m.chat.id, [])
    h.append({"role": "user", "content": m.text})
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}"},
            json={
                "model": "openai/gpt-oss-120b",
                "messages": [{"role": "system", "content": SYSTEM}] + h[-MAX:],
            },
            timeout=60,
        )
        data = r.json()
        if "choices" in data:
            answer = data["choices"][0]["message"]["content"]
            h.append({"role": "assistant", "content": answer})
            h[:] = h[-MAX:]
            bot.reply_to(m, answer)
        else:
            h.pop()
            bot.reply_to(m, "Xato: " + str(data)[:300])
    except Exception as e:
        h.pop()
        bot.reply_to(m, "Xato: " + str(e)[:300])

port = int(os.environ.get("PORT", 10000))
threading.Thread(
    target=lambda: app.run(host="0.0.0.0", port=port), daemon=True
).start()
bot.infinity_polling()
