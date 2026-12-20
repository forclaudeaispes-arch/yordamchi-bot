import os, threading, requests, telebot
from flask import Flask

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
GROQ_KEY = os.environ["GROQ_KEY"]
SYSTEM = "Sen Yordamchim isming bor, oʻzbekcha gapiradigan samimiy va aqlli yordamchisan. Qisqa va aniq javob ber."

app = Flask(__name__)

@app.route("/")
def home():
    return "ok"

@bot.message_handler(func=lambda m: True)
def reply(m):
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={
            "model": "llama-3.3-70b-versatile",
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": m.text},
            ],
        },
        timeout=60,
    )
    bot.reply_to(m, r.json()["choices"][0]["message"]["content"])

port = int(os.environ.get("PORT", 10000))
threading.Thread(
    target=lambda: app.run(host="0.0.0.0", port=port), daemon=True
).start()
bot.infinity_polling()
