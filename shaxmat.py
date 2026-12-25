import io, time, random, inspect
import chess
from telebot import types

try:
    import chessboard_image as cbi
except Exception:
    cbi = None

# daraja: (nomi, maksimal chuqurlik, soniyalik vaqt chegarasi)
LEVELS = {
    1: ("🟢 Oson", 1, 0.0),
    2: ("🟡 Oʻrta", 2, 4.0),
    3: ("🔴 Qiyin", 4, 8.0),
}

PIECES = {
    "P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
    "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚",
}
PV = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
      chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
MATE = 100000
INF = 10 ** 9

games = {}
bot = None
groq = None


class Timeout(Exception):
    pass


# ---------- Dvigatel ----------

def evaluate(board):
    score = 0
    for sq, p in board.piece_map().items():
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        adv = r if p.color == chess.WHITE else 7 - r
        cd = abs(f - 3.5) + abs(r - 3.5)
        bonus = 0
        if p.piece_type in (chess.KNIGHT, chess.BISHOP):
            bonus = int(14 - 4 * cd)
        elif p.piece_type == chess.PAWN:
            bonus = adv * 6 + (4 if 2 <= f <= 5 else 0)
        elif p.piece_type == chess.QUEEN:
            bonus = int(6 - cd)
        elif p.piece_type == chess.KING:
            bonus = -adv * 8
        v = PV[p.piece_type] + bonus
        score += v if p.color == chess.WHITE else -v
    return score if board.turn == chess.WHITE else -score


def order(board, moves):
    def key(m):
        s = 0
        if board.is_capture(m):
            victim = board.piece_type_at(m.to_square) or chess.PAWN
            attacker = board.piece_type_at(m.from_square) or chess.PAWN
            s += 10000 + 10 * PV[victim] - PV[attacker]
        if m.promotion:
            s += 5000 + PV[m.promotion]
        return -s
    return sorted(moves, key=key)


def qsearch(board, alpha, beta, deadline, qd):
    if time.time() > deadline:
        raise Timeout()
    stand = evaluate(board)
    if qd <= 0 or stand >= beta:
        return stand
    if stand > alpha:
        alpha = stand
    caps = [m for m in board.legal_moves if board.is_capture(m)]
    for m in order(board, caps):
        board.push(m)
        sc = -qsearch(board, -beta, -alpha, deadline, qd - 1)
        board.pop()
        if sc >= beta:
            return sc
        if sc > alpha:
            alpha = sc
    return alpha


def negamax(board, depth, alpha, beta, deadline):
    if time.time() > deadline:
        raise Timeout()
    moves = list(board.legal_moves)
    if not moves:
        return -(MATE + depth) if board.is_check() else 0
    if board.is_insufficient_material():
        return 0
    if depth <= 0:
        return qsearch(board, alpha, beta, deadline, 3)
    best = -INF
    for m in order(board, moves):
        board.push(m)
        sc = -negamax(board, depth - 1, -beta, -alpha, deadline)
        board.pop()
        if sc > best:
            best = sc
        if sc > alpha:
            alpha = sc
        if alpha >= beta:
            break
    return best


def choose_move(board, level, tl=None):
    _, maxd, limit = LEVELS[level]
    if tl is not None:
        limit = tl
    moves = list(board.legal_moves)
    if level == 1:
        best, bs = None, -INF
        for m in moves:
            board.push(m)
            s = MATE if board.is_checkmate() else -evaluate(board)
            board.pop()
            s += random.randint(-150, 150)
            if s > bs:
                best, bs = m, s
        return best
    b = board.copy(stack=False)
    deadline = time.time() + limit
    best = random.choice(moves)
    ordered = order(b, moves)
    for d in range(1, maxd + 1):
        try:
            cur, alpha = None, -INF
            for m in ordered:
                b.push(m)
                s = -negamax(b, d - 1, -INF, -alpha, deadline) + random.randint(0, 3)
                b.pop()
                if cur is None or s > alpha:
                    cur, alpha = m, s
            best = cur
            ordered = [best] + [x for x in ordered if x != best]
        except Timeout:
            break
    return best


# ---------- Oʻyin interfeysi ----------

def render_png(g):
    fen = g["board"].fen()
    pov = "white" if g["user"] == chess.WHITE else "black"
    kw = {"size": 560, "player_pov": pov, "show_coordinates": True}
    fn = cbi.generate_bytes if hasattr(cbi, "generate_bytes") else cbi.generate_pil
    try:
        params = inspect.signature(fn).parameters
        if not any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            kw = {k: v for k, v in kw.items() if k in params}
    except Exception:
        kw = {}
    out = fn(fen, **kw)
    if isinstance(out, (bytes, bytearray)):
        return bytes(out)
    if hasattr(out, "getvalue"):
        return out.getvalue()
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def header(g):
    side = "oq ♙" if g["user"] == chess.WHITE else "qora ♟"
    return "♟ Shaxmat · " + LEVELS[g["level"]][0] + "\nSen: " + side + "  |  Raqib: Bek"


def screen(g, note=""):
    lines = [header(g)]
    if g["last"]:
        lines.append(g["last"])
    b = g["board"]
    if b.is_check() and b.turn == g["user"]:
        lines.append("⚠️ Shox!")
    if note:
        lines.append(note)
    return "\n".join(lines)


def board_markup(g, final=False):
    """Zaxira: rasm chiqmasa, tugmali taxta."""
    board = g["board"]
    user = g["user"]
    sel = g["sel"]
    targets = set()
    if sel is not None and not final:
        targets = {mv.to_square for mv in board.legal_moves if mv.from_square == sel}
    ranks = range(7, -1, -1) if user == chess.WHITE else range(0, 8)
    files = range(0, 8) if user == chess.WHITE else range(7, -1, -1)
    kb = types.InlineKeyboardMarkup()
    for r in ranks:
        row = []
        for f in files:
            sq = chess.square(f, r)
            p = board.piece_at(sq)
            sym = PIECES[p.symbol()] if p else None
            if sq == sel:
                text = "[" + sym + "]"
            elif sq in targets:
                text = ("×" + sym) if p else "🟢"
            else:
                text = sym or "·"
            row.append(types.InlineKeyboardButton(text, callback_data="shx:sq:" + str(sq)))
        kb.row(*row)
    if final:
        kb.row(types.InlineKeyboardButton("🔁 Yana oʻynash", callback_data="menu:shaxmat"))
    else:
        kb.row(types.InlineKeyboardButton("💡 Maslahat", callback_data="shx:hint"),
               types.InlineKeyboardButton("🏳 Taslim", callback_data="shx:resign"))
    return kb


def ctrl_markup(g, final=False):
    """Haqiqiy taxta rasmi ostidagi tugmalar."""
    kb = types.InlineKeyboardMarkup(row_width=4)
    if final:
        kb.row(types.InlineKeyboardButton("🔁 Yana oʻynash", callback_data="menu:shaxmat"))
        return kb
    board = g["board"]
    sel = g["sel"]
    if sel is None:
        froms = sorted({mv.from_square for mv in board.legal_moves},
                       key=lambda s: (board.piece_type_at(s), s))
        kb.add(*[types.InlineKeyboardButton(PIECES[board.piece_at(s).symbol()] + chess.square_name(s),
                                            callback_data="shx:sq:" + str(s)) for s in froms])
    else:
        tos = sorted({mv.to_square for mv in board.legal_moves if mv.from_square == sel})
        kb.add(*[types.InlineKeyboardButton(("×" if board.piece_at(t) else "") + chess.square_name(t),
                                            callback_data="shx:sq:" + str(t)) for t in tos])
        kb.row(types.InlineKeyboardButton("↩ Orqaga", callback_data="shx:sq:" + str(sel)))
    kb.row(types.InlineKeyboardButton("💡 Maslahat", callback_data="shx:hint"),
           types.InlineKeyboardButton("🏳 Taslim", callback_data="shx:resign"))
    return kb


def refresh(g, note="", media=False, thinking=False, final=False):
    caption = screen(g, note)
    try:
        if g["img"]:
            kb = None if thinking else ctrl_markup(g, final)
            if media:
                bot.edit_message_media(types.InputMediaPhoto(render_png(g), caption=caption),
                                       chat_id=g["cid"], message_id=g["msg"], reply_markup=kb)
            else:
                bot.edit_message_caption(caption, chat_id=g["cid"], message_id=g["msg"], reply_markup=kb)
        else:
            kb = None if thinking else board_markup(g, final)
            bot.edit_message_text(caption, chat_id=g["cid"], message_id=g["msg"], reply_markup=kb)
    except Exception:
        pass


def result_text(g):
    b = g["board"]
    if b.is_checkmate():
        return "🏆 Mat! Sen gʻalaba qozonding!" if b.turn != g["user"] else "😎 Mat! Bu safar Bek yutdi."
    if b.is_stalemate():
        return "🤝 Pat. Durang!"
    return "🤝 Durang."


def finish(g, result):
    games.pop(g["cid"], None)
    refresh(g, result, media=True, final=True)


def bek_comment(san, cap, chk):
    if not (cap or chk) and random.random() > 0.15:
        return ""
    try:
        facts = "Hozirgina shaxmatda " + san + " deb yurding"
        if cap:
            facts += " va donani urding"
        if chk:
            facts += " va shox berding"
        text = groq([
            {"role": "system", "content": "Sen Bek ismli doʻstona shaxmat raqibisan. Oʻzbekcha, sen deb gapir."},
            {"role": "user", "content": facts + ". 12 soʻzdan oshmaydigan bitta quvnoq gap yoz. Faqat shu gapni yoz."},
        ])
        return text.strip().strip('"«»')[:150]
    except Exception:
        return ""


def bek_turn(g, user_san):
    board = g["board"]
    if user_san:
        g["last"] = "Sen: " + user_san
    refresh(g, "🤔 Bek oʻylayapti...", media=True, thinking=True)
    move = choose_move(board, g["level"])
    san = board.san(move)
    cap = board.is_capture(move)
    board.push(move)
    chk = board.is_check()
    g["last"] = (("Sen: " + user_san + "\n") if user_san else "") + "Bek: " + san + (" ⚠️" if chk else "")
    if board.is_game_over(claim_draw=True):
        finish(g, result_text(g))
        return
    comment = bek_comment(san, cap, chk)
    refresh(g, ("💬 " + comment) if comment else "", media=True)


def show_levels(cid):
    kb = types.InlineKeyboardMarkup(row_width=3)
    kb.add(*[types.InlineKeyboardButton(v[0], callback_data="shx:lvl:" + str(k)) for k, v in LEVELS.items()])
    bot.send_message(cid, "♟ Shaxmat! Qiyinlik darajasini tanla:", reply_markup=kb)


def show_colors(cid, level):
    kb = types.InlineKeyboardMarkup(row_width=3)
    kb.add(
        types.InlineKeyboardButton("⚪ Oq", callback_data="shx:col:" + str(level) + ":w"),
        types.InlineKeyboardButton("⚫ Qora", callback_data="shx:col:" + str(level) + ":b"),
        types.InlineKeyboardButton("🎲 Tasodifiy", callback_data="shx:col:" + str(level) + ":r"),
    )
    bot.send_message(cid, "Qaysi rangda oʻynaysan? (Oq birinchi yuradi)", reply_markup=kb)


def start_game(cid, level, color):
    if color == "w":
        user = chess.WHITE
    elif color == "b":
        user = chess.BLACK
    else:
        user = random.choice([chess.WHITE, chess.BLACK])
    games.pop(cid, None)
    g = {"cid": cid, "board": chess.Board(), "user": user, "level": level,
         "sel": None, "busy": True, "msg": None, "last": "", "img": False}
    try:
        note = ""
        if user == chess.WHITE:
            note = "Sening navbating. Pastdan donani tanla yoki yurishni yoz (masalan: e4, Nf3)."
        sent = None
        if cbi is not None:
            try:
                sent = bot.send_photo(cid, render_png(g), caption=screen(g, note), reply_markup=ctrl_markup(g))
                g["img"] = True
            except Exception:
                sent = None
        if sent is None:
            sent = bot.send_message(cid, screen(g, note), reply_markup=board_markup(g))
        g["msg"] = sent.message_id
        games[cid] = g
        if user == chess.BLACK:
            bek_turn(g, None)
    finally:
        g["busy"] = False


def play_user_move(g, move):
    board = g["board"]
    user_san = board.san(move)
    board.push(move)
    g["sel"] = None
    if board.is_game_over(claim_draw=True):
        g["last"] = "Sen: " + user_san
        finish(g, result_text(g))
        return
    bek_turn(g, user_san)


def handle_action(g, p, ack):
    board = g["board"]
    act = p[1]
    if act == "resign":
        ack()
        finish(g, "🏳 Taslim boʻldingiz. Bu safar Bek yutdi.")
        return
    if board.turn != g["user"]:
        ack()
        return
    if act == "hint":
        mv = choose_move(board, 2, tl=2.0)
        ack("💡 Maslahat: " + board.san(mv), True)
        return
    if act != "sq":
        ack()
        return
    sq = int(p[2])
    piece = board.piece_at(sq)
    mine = piece is not None and piece.color == g["user"]
    if g["sel"] is None:
        if mine:
            ack()
            g["sel"] = sq
            refresh(g, "Endi borishi kerak boʻlgan katakni tanla.")
        else:
            ack("Avval oʻz donangni tanla")
        return
    if sq == g["sel"]:
        ack()
        g["sel"] = None
        refresh(g, "Donani tanla.")
        return
    if mine:
        ack()
        g["sel"] = sq
        refresh(g, "Endi borishi kerak boʻlgan katakni tanla.")
        return
    move = chess.Move(g["sel"], sq)
    if board.piece_type_at(g["sel"]) == chess.PAWN and chess.square_rank(sq) in (0, 7):
        move = chess.Move(g["sel"], sq, promotion=chess.QUEEN)
    if move not in board.legal_moves:
        ack("Bunday yurish mumkin emas ❌")
        g["sel"] = None
        refresh(g, "Donani tanla.")
        return
    ack()
    play_user_move(g, move)


def on_chess_callback(c):
    cid = c.message.chat.id
    d = c.data or ""
    answered = [False]

    def ack(text=None, alert=False):
        if answered[0]:
            return
        answered[0] = True
        try:
            bot.answer_callback_query(c.id, text, show_alert=alert)
        except Exception:
            pass

    if d == "menu:shaxmat":
        ack()
        show_levels(cid)
        return
    p = d.split(":")
    if p[1] == "lvl":
        ack()
        show_colors(cid, int(p[2]))
        return
    if p[1] == "col":
        ack()
        start_game(cid, int(p[2]), p[3])
        return
    g = games.get(cid)
    if not g or c.message.message_id != g["msg"]:
        ack("Bu oʻyin tugagan. /shaxmat bilan yangisini boshla.")
        return
    if g["busy"]:
        ack("Bek oʻylayapti, biroz kut 🙂")
        return
    g["busy"] = True
    try:
        handle_action(g, p, ack)
    except Exception as e:
        ack("Xato: " + str(e)[:100])
    finally:
        g["busy"] = False


# ---------- Yurishni yozib kiritish (e4, Nf3, e2e4) ----------

def parse_move(board, text):
    t = (text or "").strip().replace(" ", "").replace("0-0-0", "O-O-O").replace("0-0", "O-O")
    if not t or len(t) > 8:
        return None
    for cand in (t, t[0].upper() + t[1:]):
        try:
            return board.parse_san(cand)
        except Exception:
            pass
    try:
        mv = chess.Move.from_uci(t.lower())
        if mv in board.legal_moves:
            return mv
        mv = chess.Move.from_uci(t.lower() + "q")
        if mv in board.legal_moves:
            return mv
    except Exception:
        pass
    return None


def is_move_msg(m):
    if m.content_type != "text" or not m.text or m.text.startswith("/"):
        return False
    g = games.get(m.chat.id)
    if not g or g["board"].turn != g["user"]:
        return False
    return parse_move(g["board"], m.text) is not None


def on_move_text(m):
    g = games.get(m.chat.id)
    if not g:
        return
    if g["busy"]:
        bot.reply_to(m, "Bek oʻylayapti, biroz kut 🙂")
        return
    mv = parse_move(g["board"], m.text)
    if mv is None:
        return
    g["busy"] = True
    try:
        play_user_move(g, mv)
    except Exception as e:
        bot.reply_to(m, "Xato: " + str(e)[:200])
    finally:
        g["busy"] = False


def cmd_chess(m):
    show_levels(m.chat.id)


def setup(bot_, groq_):
    global bot, groq
    bot = bot_
    groq = groq_
    bot.message_handler(commands=["shaxmat"])(cmd_chess)
    bot.message_handler(func=is_move_msg, content_types=["text"])(on_move_text)
    bot.callback_query_handler(
        func=lambda c: (c.data or "").startswith("shx:") or c.data == "menu:shaxmat"
    )(on_chess_callback)
def tekshir(m):
    try:
        if cbi is None:
            raise RuntimeError("chessboard-image kutubxonasi yuklanmadi")
        png = cbi.generate_bytes(chess.STARTING_FEN, size=400)
        bot.send_photo(m.chat.id, png, caption="✅ Rasm chizildi")
    except Exception as e:
        xato = str(e).replace(bot.token, "***")[:500]
        bot.send_message(m.chat.id, "❌ " + type(e).__name__ + ": " + xato)


def setup(bot_, groq_):
    global bot, groq
    bot = bot_
    groq = groq_
    bot.message_handler(commands=["shaxmat"])(cmd_chess)
    bot.message_handler(commands=["tekshir"])(tekshir)
    bot.message_handler(func=is_move_msg, content_types=["text"])(on_move_text)
    bot.callback_query_handler(
        func=lambda c: (c.data or "").startswith("shx:") or c.data == "menu:shaxmat"
    )(on_chess_callback)
