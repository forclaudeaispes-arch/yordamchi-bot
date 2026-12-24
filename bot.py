import os, re, json, time, base64, random, asyncio, threading, urllib.parse, requests, telebot
from telebot import types
from flask import Flask

try:
    import edge_tts
except Exception:
    edge_tts = None

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
import shaxmat
shaxmat.setup(bot, lambda *a, **k: groq(*a, **k))
GROQ_KEY = os.environ["GROQ_KEY"].strip()
GROQ = "https://api.groq.com/openai/v1"
HEAD = {"Authorization": "Bearer " + GROQ_KEY}
CHAT_MODEL = "openai/gpt-oss-120b"
VISION_MODEL = "qwen/qwen3.8-27b"
STT_MODEL = "whisper-large-v3"
TTS_VOICE = "uz-UZ-MadinaNeural"
QUIZ_TOTAL = 5
QUIZ_TIME = 30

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
voice_reply = set()
sessions = {}
polls = {}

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


def speak(cid, text):
    if edge_tts is None:
        bot.send_message(cid, "Ovoz moduli oʻrnatilmagan (requirements.txt ga edge-tts qoʻshilmagan).")
        return
    clean = re.sub(r"[*#`_]", "", text)[:1200]
    path = "/tmp/ans_" + str(cid) + ".mp3"
    try:
        async def run():
            await edge_tts.Communicate(clean, TTS_VOICE).save(path)
        asyncio.run(run())
        with open(path, "rb") as f:
            bot.send_voice(cid, f)
    except Exception as e:
        bot.send_message(cid, "Ovoz yaratib boʻlmadi: " + str(e)[:150])


def chat(m, text, voice=False):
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
        return
    if voice or m.chat.id in voice_reply:
        bot.send_chat_action(m.chat.id, "record_voice")
        speak(m.chat.id, answer)


def menu_markup():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🎨 Rasm yarat", callback_data="menu:rasm"),
        types.InlineKeyboardButton("🧠 Viktorina", callback_data="menu:viktorina"),
        types.InlineKeyboardButton("🎭 Rejim", callback_data="menu:rejim"),
        types.InlineKeyboardButton("🎤 Ovoz", callback_data="menu:ovoz"),
        types.InlineKeyboardButton("♟ Shaxmat", callback_data="menu:shaxmat"),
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
    bot.send_message(cid, "Viktorina mavzusini tanla (" + str(QUIZ_TOTAL) + " ta savol, har biriga " + str(QUIZ_TIME) + " soniya):", reply_markup=kb)


def toggle_voice(cid):
    if cid in voice_reply:
        voice_reply.discard(cid)
        bot.send_message(cid, "🔇 Ovozli javob oʻchirildi. Ovozli xabar yuborsang, baribir ovoz bilan javob beraman.")
    else:
        voice_reply.add(cid)
        bot.send_message(cid, "🔊 Ovozli javob yoqildi. Endi har bir javobimni ovoz bilan ham yuboraman. Ovozli xabar yuborsang ham tushunaman. Oʻchirish uchun yana /ovoz yoz.")


# ---------- Viktorina ----------

def gen_question(topic, asked):
    avoid = ""
    if asked:
        avoid = "Bu savollarni takrorlama: " + " | ".join(asked[-8:]) + ". "
    prompt = ('Oʻzbek tilida "' + topic + '" mavzusida 1 ta qiziqarli test savoli tuz. '
              'Qiyinlik oʻrtacha. ' + avoid + 'Tasodifiy raqam: ' + str(random.randint(1, 99999)) + '. '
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
    right = opts[correct]
    random.shuffle(opts)
    return str(d["q"])[:280], opts, opts.index(right), str(d.get("explanation", ""))[:200]


def start_quiz(cid, topic):
    sessions[cid] = {"id": random.randint(1, 10 ** 9), "topic": topic, "n": 0,
                     "score": 0, "total": QUIZ_TOTAL, "asked": []}
    next_question(cid)


def next_question(cid):
    s = sessions.get(cid)
    if not s:
        return
    if s["n"] >= s["total"]:
        finish_quiz(cid)
        return
    bot.send_chat_action(cid, "typing")
    q = None
    for _ in range(2):
        try:
            q = gen_question(s["topic"], s["asked"])
            break
        except Exception:
            pass
    if not q:
        sessions.pop(cid, None)
        bot.send_message(cid, "Savol tuzib boʻlmadi, viktorina toʻxtatildi. Yana urinib koʻr: /viktorina")
        return
    s["n"] += 1
    s["asked"].append(q[0])
    try:
        msg = bot.send_poll(cid, str(s["n"]) + "/" + str(s["total"]) + ". " + q[0], q[1],
                            type="quiz", correct_option_id=q[2], explanation=q[3],
                            is_anonymous=False, open_period=QUIZ_TIME)
        polls[msg.poll.id] = {"cid": cid, "sid": s["id"], "correct": q[2], "answer": q[1][q[2]]}
    except Exception as e:
        sessions.pop(cid, None)
        bot.send_message(cid, "Savolni yuborib boʻlmadi: " + str(e)[:150])


def finish_quiz(cid):
    s = sessions.pop(cid, None)
    if not s:
        return
    sc, tot = s["score"], s["total"]
    if sc == tot:
        note = "Ajoyib, hammasi toʻgʻri! 🏆"
    elif sc >= tot // 2 + 1:
        note = "Yaxshi natija! 👏"
    else:
        note = "Hechqisi yoʻq, keyingisida yaxshiroq boʻladi 💪"
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🔁 Yana oʻynash", callback_data="menu:viktorina"))
    bot.send_message(cid, "🏁 Viktorina tugadi!\nNatijang: " + str(sc) + "/" + str(tot) + "\n" + note, reply_markup=kb)


@bot.poll_answer_handler()
def on_poll_answer(pa):
    info = polls.pop(pa.poll_id, None)
    if not info:
        return
    s = sessions.get(info["cid"])
    if not s or s["id"] != info["sid"]:
        return
    if pa.option_ids and pa.option_ids[0] == info["correct"]:
        s["score"] += 1
    threading.Timer(4, next_question, args=[info["cid"]]).start()


@bot.poll_handler(func=lambda p: True)
def on_poll(p):
    if not p.is_closed:
        return
    info = polls.pop(p.id, None)
    if not info:
        return
    s = sessions.get(info["cid"])
    if not s or s["id"] != info["sid"]:
        return
    bot.send_message(info["cid"], "⏰ Vaqt tugadi! Toʻgʻri javob: " + info["answer"])
    threading.Timer(3, next_question, args=[info["cid"]]).start()


# ---------- Rasm ----------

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


# ---------- Buyruqlar ----------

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
    sessions.pop(m.chat.id, None)
    bot.reply_to(m, "Suhbatni yangiladim. Yangi mavzu boshlaymiz!")


@bot.message_handler(commands=["rejim"])
def cmd_rejim(m):
    show_modes(m.chat.id)


@bot.message_handler(commands=["ovoz"])
def cmd_voice(m):
    toggle_voice(m.chat.id)


@bot.message_handler(commands=["viktorina"])
def cmd_quiz(m):
    parts = m.text.split(maxsplit=1)
    if len(parts) > 1:
        start_quiz(m.chat.id, parts[1][:80])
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
    elif d == "menu:ovoz":
        toggle_voice(cid)
    elif d == "menu:yangi":
        history[cid] = []
        sessions.pop(cid, None)
        bot.send_message(cid, "Suhbatni yangiladim. Yangi mavzu boshlaymiz!")
    elif d.startswith("mode:") and d[5:] in MODES:
        mode[cid] = d[5:]
        history[cid] = []
        bot.send_message(cid, "Rejim oʻzgardi: " + MODES[d[5:]][0])
    elif d.startswith("quiz:") and d[5:] in TOPICS:
        start_quiz(cid, TOPICS[d[5:]][1])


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
        chat(m, text, voice=True)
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
        types.BotCommand("ovoz", "Ovozli javobni yoqish/oʻchirish"),
        types.BotCommand("shaxmat", "Bek bilan shaxmat oʻynash"),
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
