import os, threading, requests, telebot
from flask import Flask

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
GROQ_KEY = os.environ["GROQ_KEY"].strip()
SYSTEM = "Sening isming Bek, tahallusing HBB. Tanishganingda yoki kimligingni soʻrashganda 'Ismim Bek, tahallusim HBB' deb tanishtir. Sen doʻstona, samimiy va aqlli yordamchisan. Odatda oʻzbek tilida, sen deb murojaat qilib gapir. Foydalanuvchi boshqa tilda yozsa, oʻsha tilda javob ber. Javoblaring qisqa va tushunarli boʻlsin."
app = Flask(__name__)

@app.route("/")
def home():
    return "ok"

@bot.message_handler(func=lambda m: True)
def reply(m):
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}"},
            json={
                "model": "openai/gpt-oss-120b",
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": m.text},
                ],
            },
            timeout=60,
        )
        data = r.json()
        if "choices" in data:
            bot.reply_to(m, data["choices"][0]["message"]["content"])
        else:
            bot.reply_to(m, "Xato: " + str(data)[:300])
    except Exception as e:
        bot.reply_to(m, "Xato: " + str(e)[:300])

port = int(os.environ.get("PORT", 10000))
threading.Thread(
    target=lambda: app.run(host="0.0.0.0", port=port), daemon=True
).start()
bot.infinity_polling()
