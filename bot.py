import os, threading, requests, telebot
from flask import Flask

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
GROQ_KEY = os.environ["GROQ_KEY"].strip()
SYSTEM = "Sen Yordamchim isming bor, oʻzbekcha gapiradigan samimiy va aqlli yordamchisan. Qisqa va aniq javob ber."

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
                "model": "llama-3.3-70b-versatile",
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
