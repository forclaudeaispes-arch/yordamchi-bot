import os, json, time, base64, random, threading, urllib.parse, requests, telebot
from telebot import types
from flask import Flask

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
GROQ_KEY = os.environ["GROQ_KEY"].strip()
GROQ = "https://api.groq.com/openai/v1"
HEAD = {"Authorization": "Bearer " + GROQ_KEY}
CHAT_MODEL = "openai/gpt-oss-120b"
VISION_MODEL = "qwen/qwen3.8-27b"
STT_MODEL = "whisper-large-v3"

BASE = ("Sening isming Bek, tahallusing HBB. Tanishganingda yoki kimligingni soʻrashganda "
        "'Ismim Bek, tahallusim HBB' deb tanishtir. Sen doʻstona, samimiy va aqlli yordamchisan. "
        "Odatda oʻzbek tilida, sen deb murojaat qilib gapir. Foydalanuvchi boshqa tilda yozsa, "
        "oʻsha tilda javob ber. Javoblaring qisqa va tushunarli boʻlsin. ")

MODES = {
    "oddiy": ("💬 Oddiy", ""),
    "oqituvchi": ("🎓 Oʻqituvchi", "Hozir sen sabrli oʻqituvchisan: mavzuni oddiy tilda, misollar bilan tushuntir, oxirida bitta tekshiruvchi savol ber."),
    "tarjimon": ("🌐 Tarjimon", "Hozir sen tarjimonsan: foydalanuvchi yozgan matnni oʻzbek, ingliz va rus tillari orasida tarjima qil (oʻzbekcha boʻlsa inglizchaga, boshqa tilda boʻlsa oʻzbekchaga). Faqat tarjimani yoz."),
    "hazilkash": ("😄 Hazilkash", "Hozir sen hazilkash doʻstsan: quvnoq, yengil va kulgili gapir, lekin hech kimni haqorat qilma."),
    "kod": ("💻 Kod yordamchisi", "Hozir sen dasturlash yordamchisisan: kodni aniq yoz, qisqa tushuntir, xatolarni topishda yordam ber."),
}

TOPICS = {
    "umumiy": ("🌍 Umumiy bilim", "umumiy bilim"),
    "uz": ("🇺🇿 Oʻzbekiston", "Oʻzbekiston tarixi, geografiyasi va madaniyati"),
    "texno": ("💻 Texnologiya", "texnologiya va internet"),
    "sport": ("⚽ Sport", "sport"),
    "kino": ("🎬 Kino va musiqa", "kino va musiqa"),
}

MAX = 10
history = {}
mode = {}

app = Flask(__name__)


@app.route("/")
def home():
    return "ok"


def groq(messages, model=CHAT_MODEL):
    r = requests.post(GROQ + "/chat/completions", headers=HEAD,
                      json={"model": model, "messages": messages}, timeout=90)
    data = r.json()
    if "choices" in data:
        return data["choices"][0]["message"]["content"] or ""
    raise Exception(str(data)[:300])


def system_for(cid):
    return BASE + MODES[mode.get(cid, "oddiy")][1]


def send_long(m, text):
    text = text or "(boʻsh javob)"
    for i in range(0, len(text), 4000):
        chunk = text[i:i + 4000]
        if i == 0:
            bot.reply_to(m, chunk)
        else:
            bot.send_message(m.chat.id, chunk)


def chat(m, text):
    h = history.setdefault(m.chat.id, [])
    h.append({"role": "user", "content": text})
    try:
        answer = groq([{"role": "system", "content": system_for(m.chat.id)}] + h[-MAX:])
        h.append({"role": "assistant", "content": answer})
        h[:] = h[-MAX:]
        send_long(m, answer)
    except Exception as e:
        h.pop()
        bot.reply_to(m, "Xato: " + str(e)[:300])


def menu_markup():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🎨 Rasm yarat", callback_data="menu:rasm"),
        types.InlineKeyboardButton("🧠 Viktorina", callback_data="menu:viktorina"),
        types.InlineKeyboardButton("🎭 Rejim", callback_data="menu:rejim"),
        types.InlineKeyboardButton("🧹 Yangi suhbat", callback_data="menu:yangi"),
    )
    return kb


def show_modes(cid):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(*[types.InlineKeyboardButton(v[0], callback_data="mode:" + k) for k, v in MODES.items()])
    bot.send_message(cid, "Qaysi rejimda gaplashamiz?", reply_markup=kb)


def show_topics(cid):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(*[types.InlineKeyboardButton(v[0], callback_data="quiz:" + k) for k, v in TOPICS.items()])
    bot.send_message(cid, "Viktorina mavzusini tanla:", reply_markup=kb)


def send_quiz(cid, topic):
    try:
        bot.send_chat_action(cid, "typing")
        prompt = ('Oʻzbek tilida "' + topic + '" mavzusida 1 ta qiziqarli test savoli tuz. '
                  'Qiyinlik oʻrtacha. Tasodifiy raqam: ' + str(random.randint(1, 99999)) + '. '
                  'Format: {"q": "savol", "options": ["A", "B", "C", "D"], "correct": 0, "explanation": "qisqa izoh"}. '
                  '"correct" - toʻgʻri javob indeksi (0 dan 3 gacha). Variantlar roppa-rosa 4 ta va 90 belgidan qisqa. '
                  'Savol 250 belgidan, izoh 180 belgidan qisqa boʻlsin.')
        raw = groq([
            {"role": "system", "content": "You write quiz questions. Reply with ONLY valid JSON, no markdown."},
            {"role": "user", "content": prompt},
        ])
        d = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
        opts = [str(o)[:100] for o in d["options"]][:4]
        correct = int(d["correct"])
        if len(opts) != 4 or not 0 <= correct < 4:
            raise Exception("savol formati notoʻgʻri")
        bot.send_poll(cid, str(d["q"])[:300], opts, type="quiz", correct_option_id=correct,
                      explanation=str(d.get("explanation", ""))[:200], is_anonymous=False)
    except Exception as e:
        bot.send_message(cid, "Savol tuzib boʻlmadi, yana urinib koʻr. (" + str(e)[:100] + ")")


def gen_image(prompt_en):
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt_en)
           + "?width=1024&height=1024&nologo=true&model=flux&seed=" + str(random.randint(1, 10 ** 6)))
    code = None
    for _ in range(3):
        r = requests.get(url, timeout=120)
        code = r.status_code
        if code == 200 and r.headers.get("content-type", "").startswith("image"):
            return r.content, code
        time.sleep(4)
    return None, code


@bot.message_handler(commands=["start", "help", "menu"])
def start(m):
    bot.send_message(
        m.chat.id,
        "Salom! Ismim Bek, tahallusim HBB 👋\n\n"
        "Men bilan gaplashishing, ovozli xabar yuborishing yoki rasm tashlashing mumkin. "
        "Yana rasm chizaman va viktorina oʻtkazaman.\n\nQuyidan tanla yoki oddiy yozaver:",
        reply_markup=menu_markup())


@bot.message_handler(commands=["yangi"])
def reset(m):
    history[m.chat.id] = []
    bot.reply_to(m, "Suhbatni yangiladim. Yangi mavzu boshlaymiz!")


@bot.message_handler(commands=["rejim"])
def cmd_rejim(m):
    show_modes(m.chat.id)


@bot.message_handler(commands=["viktorina"])
def cmd_quiz(m):
    parts = m.text.split(maxsplit=1)
    if len(parts) > 1:
        send_quiz(m.chat.id, parts[1][:80])
    else:
        show_topics(m.chat.id)


@bot.message_handler(commands=["rasm"])
def cmd_image(m):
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
        img, code = gen_image(prompt)
        if img:
            bot.send_photo(m.chat.id, img, caption=parts[1][:200])
        else:
            bot.reply_to(m, "Rasm chiqmadi (kod " + str(code) + "). Birozdan keyin qayta urinib koʻr.")
    except Exception as e:
        bot.reply_to(m, "Xato: " + str(e)[:300])


@bot.callback_query_handler(func=lambda c: True)
def on_callback(c):
    cid = c.message.chat.id
    d = c.data or ""
    bot.answer_callback_query(c.id)
    if d == "menu:rasm":
        bot.send_message(cid, "Rasm uchun shunday yoz:\n/rasm oyda uxlayotgan mushuk")
    elif d == "menu:viktorina":
        show_topics(cid)
    elif d == "menu:rejim":
        show_modes(cid)
    elif d == "menu:yangi":
        history[cid] = []
        bot.send_message(cid, "Suhbatni yangiladim. Yangi mavzu boshlaymiz!")
    elif d.startswith("mode:") and d[5:] in MODES:
        mode[cid] = d[5:]
        history[cid] = []
        bot.send_message(cid, "Rejim oʻzgardi: " + MODES[d[5:]][0])
    elif d.startswith("quiz:") and d[5:] in TOPICS:
        send_quiz(cid, TOPICS[d[5:]][1])


@bot.message_handler(content_types=["voice", "audio"])
def on_voice(m):
    try:
        bot.send_chat_action(m.chat.id, "typing")
        f = m.voice or m.audio
        fi = bot.get_file(f.file_id)
        data = bot.download_file(fi.file_path)
        r = requests.post(GROQ + "/audio/transcriptions", headers=HEAD,
                          files={"file": ("voice.ogg", data)}, data={"model": STT_MODEL}, timeout=90)
        text = (r.json().get("text") or "").strip()
        if not text:
            bot.reply_to(m, "Ovozni tushunolmadim, qayta yuborib koʻr.")
            return
        bot.reply_to(m, "🎤 " + text)
        chat(m, text)
    except Exception as e:
        bot.reply_to(m, "Xato: " + str(e)[:300])


@bot.message_handler(content_types=["photo"])
def on_photo(m):
    try:
        bot.send_chat_action(m.chat.id, "typing")
        fi = bot.get_file(m.photo[-1].file_id)
        b64 = base64.b64encode(bot.download_file(fi.file_path)).decode()
        q = m.caption or "Bu rasmda nima bor? Oʻzbek tilida qisqa tushuntir."
        answer = groq([
            {"role": "system", "content": system_for(m.chat.id)},
            {"role": "user", "content": [
                {"type": "text", "text": q},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
            ]},
        ], VISION_MODEL)
        h = history.setdefault(m.chat.id, [])
        h.append({"role": "user", "content": "[rasm yubordim] " + q})
        h.append({"role": "assistant", "content": answer})
        h[:] = h[-MAX:]
        send_long(m, answer)
    except Exception as e:
        bot.reply_to(m, "Xato: " + str(e)[:300])


@bot.message_handler(content_types=["text"])
def on_text(m):
    chat(m, m.text)


try:
    bot.set_my_commands([
        types.BotCommand("start", "Menyu"),
        types.BotCommand("rasm", "Rasm yaratish"),
        types.BotCommand("viktorina", "Viktorina oʻynash"),
        types.BotCommand("rejim", "Rejimni tanlash"),
        types.BotCommand("yangi", "Suhbatni yangilash"),
    ])
except Exception:
    pass

port = int(os.environ.get("PORT", 10000))
threading.Thread(
    target=lambda: app.run(host="0.0.0.0", port=port), daemon=True
).start()
bot.infinity_polling()
