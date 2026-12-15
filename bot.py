import os
import json
import html
import time
import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from flask import Flask
from threading import Thread

# --- اطلاعات ربات شما ---
TOKEN = '8804610187:AAFwBFQl-HJ8ZDv-RPoeV2tVETrjcUe5czo'
ADMIN_ID = '6870511628'
BOT_USERNAME = 'BarnameAChatsBot'
ARCHIVE_FILE = 'archive.json'

bot = telebot.TeleBot(TOKEN)

# --- سیستم بیدار نگه‌داشتن ربات (Keep Alive) ---
app = Flask(__name__)

@app.route('/')
def home():
    return "ربات بیدار است و با قدرت کار می‌کند! 🚀"

def run_web_server():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web_server)
    t.start()

# --- ذخیره و بازیابی آرشیو پیام‌های خوانده‌شده ---
def load_archive():
    if os.path.exists(ARCHIVE_FILE):
        try:
            with open(ARCHIVE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_archive():
    try:
        with open(ARCHIVE_FILE, 'w', encoding='utf-8') as f:
            json.dump(read_messages, f, ensure_ascii=False)
    except Exception:
        pass

# --- حافظه موقت ربات ---
active_chats = {}               # چت‌های یک‌طرفه
pending_messages = {}           # صندوق پیام‌های خوانده‌نشده
read_messages = load_archive()  # آرشیو پیام‌های خوانده‌شده (مخصوص ادمین)
blocked_users = {}              # لیست بلاک
waiting_list = []               # صف انتظار
random_chats = {}               # چت‌های رندوم
message_logs = []               # دوربین مداربسته‌ی ادمین (تاریخچه پیام‌ها)
users_info = {}                 # ذخیره مشخصات کاربران برای نمایش به ادمین

MENU_BUTTONS = {
    "🔗 به یه ناشناس وصلم کن!",
    "💌 به مخاطب خاصم وصلم کن!",
    "لینک ناشناس من 📬",
    "👥 پیام ناشناس به گروه",
    "افزایش امتیاز 🏆",
    "راهنما",
}

# --- تابع ذخیره تاریخچه پیام‌ها ---
def log_activity(sender, target, msg_type, text=""):
    sender_name = users_info.get(sender, {}).get('name', 'ناشناس')
    preview = text[:150] if text else f"[{msg_type}]"
    log_text = f"👤 {sender_name} ({sender}) ➔ 👤 {target}\n💬 {preview}\n"
    message_logs.append(log_text)
    if len(message_logs) > 100:
        message_logs.pop(0)

# --- تابع ساخت کیبورد اصلی ---
def main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(KeyboardButton("🔗 به یه ناشناس وصلم کن!"))
    markup.add(KeyboardButton("💌 به مخاطب خاصم وصلم کن!"))
    markup.add(KeyboardButton("لینک ناشناس من 📬"), KeyboardButton("👥 پیام ناشناس به گروه"))
    markup.add(KeyboardButton("افزایش امتیاز 🏆"), KeyboardButton("راهنما"))
    return markup

# --- تابع ارسال خودکار مشخصات فرستنده + دکمه پی‌وی برای ادمین ---
def send_admin_sender_info(admin_id, msg_data, reply_to_id=None):
    sender_id = msg_data['sender_id']
    cached_info = users_info.get(sender_id, {})
    name = cached_info.get('name') or msg_data.get('sender_name') or 'نامشخص'
    username = cached_info.get('username') or msg_data.get('sender_username') or 'ندارد'

    safe_name = html.escape(name)
    has_username = username and username != 'ندارد'
    username_text = f"@{html.escape(username)}" if has_username else "ندارد"

    info_text = (
        f"🕵️‍♂️ <b>مشخصات فرستنده:</b>\n"
        f"👤 نام: {safe_name}\n"
        f"🔗 یوزرنیم: {username_text}\n"
        f"🆔 آیدی عددی: <code>{sender_id}</code>"
    )

    chat_url = f"https://t.me/{username}" if has_username else f"tg://user?id={sender_id}"
    chat_markup = InlineKeyboardMarkup()
    chat_markup.add(InlineKeyboardButton("شروع چت در پی‌وی 💬", url=chat_url))

    try:
        bot.send_message(
            admin_id,
            info_text,
            parse_mode="HTML",
            reply_markup=chat_markup,
            reply_to_message_id=reply_to_id
        )
    except Exception:
        fallback_text = (
            f"{info_text}\n\n"
            f"⚠️ <i>حریم خصوصی این کاربر دکمه ورود مستقیم را بسته است؛ آیدی عددی بالا را کپی کنید.</i>"
        )
        try:
            bot.send_message(
                admin_id,
                fallback_text,
                parse_mode="HTML",
                reply_to_message_id=reply_to_id
            )
        except Exception:
            pass

# --- تابع ارسال پیام ناشناس + ارسال خودکار مشخصات برای ادمین ---
def deliver_message_to_user(user_id, msg_data, extra_row=None):
    sender_id = msg_data['sender_id']
    markup = InlineKeyboardMarkup(row_width=2)
    reply_btn = InlineKeyboardButton("پاسخ ✍️", callback_data=f"reply_{sender_id}")
    block_btn = InlineKeyboardButton("بلاک ⛔", callback_data=f"block_{sender_id}")
    markup.add(reply_btn, block_btn)

    if extra_row:
        markup.add(*extra_row)

    try:
        sent_msg = bot.copy_message(
            chat_id=user_id,
            from_chat_id=sender_id,
            message_id=msg_data['orig_msg_id'],
            reply_markup=markup
        )
        if user_id == ADMIN_ID:
            send_admin_sender_info(user_id, msg_data, reply_to_id=sent_msg.message_id)
        return True
    except Exception:
        return False

# --- دستور ادمین برای دیدن تاریخچه پیام‌ها ---
@bot.message_handler(commands=['log', 'logs'])
def show_logs(message):
    if str(message.from_user.id) != ADMIN_ID:
        bot.reply_to(message, "⛔ شما دسترسی به این بخش را ندارید!")
        return
        
    if not message_logs:
        bot.reply_to(message, "📭 تاریخچه پیام‌ها هنوز خالی است.")
        return
        
    log_text = "📜 **گزارش آخرین پیام‌های ارسال شده در ربات:**\n\n"
    log_text += "\n".join(message_logs[-25:]) 
    bot.send_message(message.chat.id, log_text)

# --- دستور خروج از چت رندوم /stop ---
@bot.message_handler(commands=['stop'])
def stop_command(message):
    user_id = str(message.from_user.id)
    
    if user_id in waiting_list:
        waiting_list.remove(user_id)
        bot.reply_to(message, "جستجو لغو شد ❌", reply_markup=main_menu())
        
    elif user_id in random_chats:
        partner_id = random_chats[user_id]
        del random_chats[user_id]
        if partner_id in random_chats:
            del random_chats[partner_id]
            bot.send_message(partner_id, "❌ مخاطب ناشناس مکالمه رو قطع کرد.\nبرای چت جدید دوباره دکمه رندوم رو بزن.", reply_markup=main_menu())
            
        bot.reply_to(message, "مکالمه قطع شد ❌", reply_markup=main_menu())
    else:
        bot.reply_to(message, "شما در حال چت یا در صف انتظار نیستید.", reply_markup=main_menu())

# --- واکنش به دستور /start ---
@bot.message_handler(commands=['start'])
def start_command(message):
    user_id = str(message.from_user.id)
    users_info[user_id] = {
        'name': message.from_user.first_name or "بدون نام",
        'username': message.from_user.username or "ندارد"
    }
    
    if user_id in random_chats or user_id in waiting_list:
        stop_command(message)
        
    text_parts = message.text.split()
    if len(text_parts) > 1:
        target_id = str(text_parts[1])
        if target_id == user_id:
            bot.reply_to(message, "❌ نمی‌تونی به خودت پیام ناشناس بدی!", reply_markup=main_menu())
            return
            
        active_chats[user_id] = target_id
        bot.reply_to(message, "✍️ در حال نوشتن پیام ناشناس هستی. هر چی تو دلته بفرست:", reply_markup=main_menu())
    else:
        welcome_text = "سلام! ✋🏼 به ربات پیام ناشناس خوش اومدی.\nلطفاً از گزینه‌های زیر استفاده کن:"
        bot.reply_to(message, welcome_text, reply_markup=main_menu())

# --- دستور دریافت پیام‌های جدید /newmsg ---
@bot.message_handler(commands=['newmsg'])
def get_new_messages(message):
    user_id = str(message.from_user.id)
    
    if user_id in pending_messages and len(pending_messages[user_id]) > 0:
        msg_data = pending_messages[user_id].pop(0)
        sender_id = msg_data['sender_id']

        if user_id == ADMIN_ID:
            if user_id not in read_messages:
                read_messages[user_id] = []
            read_messages[user_id].append(msg_data)
            if len(read_messages[user_id]) > 30:
                read_messages[user_id].pop(0)
            save_archive()

        ok = deliver_message_to_user(user_id, msg_data)
        if not ok:
            bot.reply_to(message, "❌ این پیام به دلیل نامعلومی قابل نمایش نیست.")
            return

        try:
            bot.send_message(sender_id, "این پیامت ☝️ رو دید!", reply_to_message_id=msg_data['orig_msg_id'])
        except Exception:
            pass
    else:
        if user_id == ADMIN_ID:
            bot.reply_to(message, "صندوق پیام‌های جدید شما خالی است!\nبرای دیدن پیام‌های قبلی دستور /oldmsg را بزنید.")
        else:
            bot.reply_to(message, "صندوق پیام‌های شما خالی است!")

# --- دستور مشاهده پیام‌های قبلی (فقط ادمین) /oldmsg ---
@bot.message_handler(commands=['oldmsg'])
def get_old_messages(message):
    user_id = str(message.from_user.id)
    if user_id != ADMIN_ID:
        bot.reply_to(message, "⛔ شما دسترسی به این بخش را ندارید!")
        return

    history = read_messages.get(user_id, [])

    if not history:
        bot.reply_to(message, "📭 هنوز هیچ پیام خوانده‌شده‌ای در آرشیو ندارید.")
        return

    idx = len(history) - 1
    extra = [InlineKeyboardButton("پیام قبلی‌تر ⏮", callback_data=f"prevmsg_{idx - 1}")] if idx > 0 else None
    ok = deliver_message_to_user(user_id, history[idx], extra_row=extra)
    if not ok:
        bot.reply_to(message, "❌ امکان بازیابی این پیام وجود ندارد.")

# --- هندل کردن دکمه‌های شیشه‌ای ---
@bot.callback_query_handler(func=lambda call: call.data.startswith(('reply_', 'block_', 'prevmsg_')))
def handle_inline_callback(call):
    user_id = str(call.from_user.id)
    action, param = call.data.split('_', 1)
    
    if action == 'reply':
        if user_id in random_chats or user_id in waiting_list:
            bot.answer_callback_query(call.id, "اول با /stop از چت فعلی خارج شو!", show_alert=True)
            return
            
        active_chats[user_id] = param
        bot.send_message(user_id, "✍️ پیام یا فایل بعدی خود را بفرستید:", reply_to_message_id=call.message.message_id)
        bot.answer_callback_query(call.id)
        
    elif action == 'block':
        if user_id not in blocked_users:
            blocked_users[user_id] = []
        if param not in blocked_users[user_id]:
            blocked_users[user_id].append(param)
            
        bot.answer_callback_query(call.id, "کاربر بلاک شد ⛔", show_alert=True)
        bot.edit_message_reply_markup(chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=None)

    elif action == 'prevmsg':
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ دسترسی غیرمجاز!", show_alert=True)
            return

        try:
            idx = int(param)
        except ValueError:
            bot.answer_callback_query(call.id, "خطا در بازیابی پیام.")
            return

        history = read_messages.get(user_id, [])
        if 0 <= idx < len(history):
            extra = [InlineKeyboardButton("پیام قبلی‌تر ⏮", callback_data=f"prevmsg_{idx - 1}")] if idx > 0 else None
            ok = deliver_message_to_user(user_id, history[idx], extra_row=extra)
            if ok:
                bot.answer_callback_query(call.id)
            else:
                bot.answer_callback_query(call.id, "❌ این پیام قابل نمایش نیست.", show_alert=True)
        else:
            bot.answer_callback_query(call.id, "پیام قدیمی‌تری در آرشیو نیست.", show_alert=True)

# --- منوها ---
@bot.message_handler(func=lambda message: message.text == "لینک ناشناس من 📬")
def send_my_link(message):
    bot.reply_to(message, f"لینک اختصاصی شما:\n🔗 t.me/{BOT_USERNAME}?start={message.from_user.id}")

@bot.message_handler(func=lambda message: message.text == "راهنما")
def help_menu(message):
    if str(message.from_user.id) == ADMIN_ID:
        bot.reply_to(message, "دستورات ربات:\n/newmsg : دریافت پیام جدید\n/oldmsg : آرشیو پیام‌های قبلی\n/log : گزارش پیام‌ها\n/stop : قطع چت رندوم")
    else:
        bot.reply_to(message, "برای قطع مکالمه رندوم از /stop استفاده کنید.")

# --- چت رندوم ---
@bot.message_handler(func=lambda message: message.text == "🔗 به یه ناشناس وصلم کن!")
def random_chat(message):
    user_id = str(message.from_user.id)
    
    if user_id in random_chats:
        bot.reply_to(message, "شما در حال حاضر به یک نفر وصل هستید! (لغو: /stop)")
        return
    if user_id in waiting_list:
        bot.reply_to(message, "شما در صف انتظار هستید... ⏳ (لغو: /stop)")
        return
        
    if waiting_list:
        partner_id = waiting_list.pop(0)
        random_chats[user_id] = partner_id
        random_chats[partner_id] = user_id
        bot.send_message(user_id, "✅ به یه ناشناس وصل شدی! سلام کن 👋")
        bot.send_message(partner_id, "✅ به یه ناشناس وصل شدی! سلام کن 👋")
    else:
        waiting_list.append(user_id)
        bot.reply_to(message, "⏳ در حال جستجو... منتظر بمانید.")

@bot.message_handler(func=lambda message: message.text == "💌 به مخاطب خاصم وصلم کن!")
def special_contact(message):
    msg = bot.reply_to(message, "آیدی عددی فرد مورد نظر را بفرستید:")
    bot.register_next_step_handler(msg, process_target_id)

def process_target_id(message):
    user_id = str(message.from_user.id)
    raw_text = (message.text or "").strip()

    if raw_text.startswith('/') or raw_text in MENU_BUTTONS:
        bot.process_new_messages([message])
        return

    if not raw_text or not raw_text.isdigit():
        bot.reply_to(message, "❌ آیدی نامعتبره! (فقط عدد)\nاگر منصرف شدی، یکی از دکمه‌های منو یا /start رو بزن.")
        return

    target_id = str(int(raw_text))
    if target_id == user_id:
        bot.reply_to(message, "❌ نمی‌تونی به خودت پیام بدی!")
        return

    active_chats[user_id] = target_id
    bot.reply_to(message, "✅ متصل شدی! فایلت یا پیامت رو بفرست:")

@bot.message_handler(func=lambda message: message.text == "👥 پیام ناشناس به گروه")
def group_message(message):
    bot.reply_to(message, "ابتدا ربات را به گروه اضافه کنید.")

@bot.message_handler(func=lambda message: message.text == "افزایش امتیاز 🏆")
def increase_score(message):
    bot.reply_to(message, "🎁 امتیاز فعلی شما: ۰")

# --- دریافت تمام فایل‌ها ---
@bot.message_handler(content_types=['text', 'photo', 'video', 'audio', 'voice', 'document', 'animation', 'sticker'])
def handle_all_messages(message):
    sender_id = str(message.from_user.id)
    users_info[sender_id] = {
        'name': message.from_user.first_name or "بدون نام",
        'username': message.from_user.username or "ندارد"
    }
    
    # ۱. چت رندوم دوطرفه
    if sender_id in random_chats:
        partner_id = random_chats[sender_id]
        try:
            bot.copy_message(partner_id, sender_id, message.message_id)
            log_activity(sender_id, partner_id, message.content_type, message.text)
        except Exception:
            bot.reply_to(message, "❌ کاربر مقابل مکالمه را قطع کرده است.")
            del random_chats[sender_id]
            if partner_id in random_chats:
                del random_chats[partner_id]
        return
    
    # ۲. پیام یک‌طرفه
    if sender_id in active_chats:
        target_id = active_chats[sender_id]
        
        if target_id in blocked_users and sender_id in blocked_users[target_id]:
            bot.reply_to(message, "❌ متاسفانه بلاک شده‌اید.")
            del active_chats[sender_id]
            return
        
        log_activity(sender_id, target_id, message.content_type, message.text)
        
        if target_id not in pending_messages:
            pending_messages[target_id] = []
            
        pending_messages[target_id].append({
            'sender_id': sender_id,
            'sender_name': message.from_user.first_name or "بدون نام",
            'sender_username': message.from_user.username or "ندارد",
            'orig_msg_id': message.message_id
        })
        
        again_markup = InlineKeyboardMarkup()
        again_markup.add(InlineKeyboardButton("ارسال پیام بعدی 🔁", callback_data=f"reply_{target_id}"))

        try:
            bot.send_message(target_id, "📬 شما یک پیام ناشناس جدید دارید !\n\nجهت دریافت کلیک کنید 👈 /newmsg")
            bot.reply_to(message, "ارسال شد 😊", reply_markup=again_markup)
        except Exception:
            bot.reply_to(message, "❌ کاربر ربات رو بلاک کرده است.")
            
        del active_chats[sender_id]
        
    else:
        bot.reply_to(
            message,
            "⚠️ هنوز گیرنده‌ای انتخاب نشده است!\nاگر از طریق لینک ناشناس وارد شدید، دکمه START پایین صفحه را بزنید (یا دوباره روی لینک بزنید) و سپس پیام خود را بفرستید.",
            reply_markup=main_menu()
        )

# روشن کردن وب‌سرور برای بیدار ماندن در Render
keep_alive()

# پاکسازی اتصال قبلی برای جلوگیری از تداخل دو نسخه هنگام آپدیت
try:
    bot.remove_webhook()
    time.sleep(1)
except Exception:
    pass

# روشن کردن ربات تلگرام
bot.infinity_polling(skip_pending=False)
