import telebot
import sqlite3
import csv
import os
from datetime import datetime
from flask import Flask
from threading import Thread
import time

# Flask Web Server (Render မှာ Run ဖို့အတွက် မဖြစ်မနေလိုပါတယ်)
app = Flask('')

@app.route('/')
def home():
    return "I am alive"

def run():
  app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# ---------------- BOT CODE START ----------------

# Token ကို Environment Variable ကနေ ယူတာ ပိုလုံခြုံပါတယ်
# လောလောဆယ် ခင်ဗျား Token ထည့်ထားပေးပါတယ်
BOT_TOKEN = '8124352057:AAGwJvv87gnaqDhjFBHuGmbodk_5qySCZHw'

bot = telebot.TeleBot(BOT_TOKEN)

# Database Setup
def get_db():
    conn = sqlite3.connect('finance_bot.db', check_same_thread=False)
    conn.execute('''CREATE TABLE IF NOT EXISTS transactions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  user_id INTEGER, 
                  type TEXT, 
                  amount REAL, 
                  category TEXT, 
                  date TEXT,
                  timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit()
    return conn

# /start
@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    text = """
    📊 <b>ငွေစာရင်း Bot မှ ကြိုဆိုပါတယ်!</b>
    
    အသုံးပြုနည်းများ:
    • /in 10000 လစာ - ဝင်ငွေထည့်ရန်
    • /ex 3000 မုန့်ဖိုး - ထွက်ငွေထည့်ရန်
    • /list - ဒီနေ့စာရင်းကြည့်ရန်
    • /history - နောက်ဆုံး ၁၀ ခု ကြည့်ရန်
    • /monthly - ဒီလအတွက် လချုပ်ကြည့်ရန်
    • /del [No] - စာရင်းဖျက်ရန် (ဥပမာ - /del 1)
    • /export - Excel (CSV) ဖိုင်ထုတ်ရန်
    """
    bot.reply_to(message, text, parse_mode="HTML")

# /in
@bot.message_handler(commands=['in'])
def add_income(message):
    save_transaction(message, 'Income')

# /ex
@bot.message_handler(commands=['ex'])
def add_expense(message):
    save_transaction(message, 'Expense')

def save_transaction(message, trans_type):
    try:
        parts = message.text.split(maxsplit=2)
        if len(parts) < 2:
            raise ValueError
        
        amount = float(parts[1])
        category = parts[2] if len(parts) > 2 else "-"
        date = datetime.now().strftime("%Y-%m-%d")
        
        conn = get_db()
        conn.execute("INSERT INTO transactions (user_id, type, amount, category, date) VALUES (?, ?, ?, ?, ?)",
                  (message.from_user.id, trans_type, amount, category, date))
        conn.commit()
        conn.close()
        
        icon = "jq" if trans_type == 'Income' else "ed"
        bot.reply_to(message, f"✅ {trans_type} မှတ်ပြီးပါပြီ။\n💰 {amount:,.0f} Ks ({category})")
        
    except ValueError:
        bot.reply_to(message, "⚠️ အသုံးပြုပုံမှားနေပါတယ်။\nနမူနာ: /in 10000 လစာ")

# /list
@bot.message_handler(commands=['list'])
def get_daily_list(message):
    today = datetime.now().strftime("%Y-%m-%d")
    send_summary(message, today, "ဒီနေ့")

# /monthly
@bot.message_handler(commands=['monthly'])
def get_monthly_list(message):
    current_month = datetime.now().strftime("%Y-%m")
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT SUM(amount) FROM transactions WHERE user_id=? AND type='Income' AND date LIKE ?", (message.from_user.id, f'{current_month}%'))
    total_in = c.fetchone()[0] or 0
    c.execute("SELECT SUM(amount) FROM transactions WHERE user_id=? AND type='Expense' AND date LIKE ?", (message.from_user.id, f'{current_month}%'))
    total_ex = c.fetchone()[0] or 0
    conn.close()
    
    text = f"📅 <b>လချုပ်စာရင်း ({current_month})</b>\n\n"
    text += f"jq ဝင်ငွေစုစုပေါင်း: {total_in:,.0f} Ks\n"
    text += f"ed ထွက်ငွေစုစုပေါင်း: {total_ex:,.0f} Ks\n"
    text += f"------------------\n"
    text += f"💰 လက်ကျန်: {total_in - total_ex:,.0f} Ks"
    bot.reply_to(message, text, parse_mode="HTML")

# /history
@bot.message_handler(commands=['history'])
def get_history(message):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, type, amount, category, date FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 10", (message.from_user.id,))
    data = c.fetchall()
    conn.close()
    
    if not data:
        bot.reply_to(message, "မှတ်တမ်းမရှိသေးပါ။")
        return

    res = "📜 <b>နောက်ဆုံးမှတ်တမ်း ၁၀ ခု</b>\n\n"
    for row in data:
        icon = "jq" if row[1] == 'Income' else "ed"
        res += f"{row[0]}. {icon} {row[2]:,.0f} ({row[3]}) - {row[4]}\n"
    bot.reply_to(message, res, parse_mode="HTML")

# /del
@bot.message_handler(commands=['del'])
def delete_transaction(message):
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ ဖျက်ချင်တဲ့ နံပါတ်ထည့်ပါ။ (ဥပမာ: /del 5)")
            return
        trans_id = int(parts[1])
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT id FROM transactions WHERE id=? AND user_id=?", (trans_id, message.from_user.id))
        if c.fetchone():
            c.execute("DELETE FROM transactions WHERE id=?", (trans_id,))
            conn.commit()
            bot.reply_to(message, f"🗑️ အမှတ်စဉ် {trans_id} ကို ဖျက်လိုက်ပါပြီ။")
        else:
            bot.reply_to(message, "⚠️ ဒီနံပါတ်နဲ့ စာရင်းမရှိပါ (သို့) ခင်ဗျားပိုင်တဲ့စာရင်းမဟုတ်ပါ။")
        conn.close()
    except ValueError:
        bot.reply_to(message, "⚠️ နံပါတ်မှားနေပါတယ်။")

# /export
@bot.message_handler(commands=['export'])
def export_data(message):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, type, amount, category, date, timestamp FROM transactions WHERE user_id=?", (message.from_user.id,))
    data = c.fetchall()
    conn.close()
    if not data:
        bot.reply_to(message, "ထုတ်စရာ Data မရှိသေးပါ။")
        return
    filename = f"finance_export_{message.from_user.id}.csv"
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['ID', 'Type', 'Amount', 'Category', 'Date', 'Timestamp'])
        writer.writerows(data)
    with open(filename, 'rb') as f:
        bot.send_document(message.chat.id, f, caption="📊 ခင်ဗျားရဲ့ စာရင်းဖိုင်ရပါပြီ။")
    os.remove(filename)

def send_summary(message, date_str, title):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, type, amount, category FROM transactions WHERE user_id=? AND date=?", (message.from_user.id, date_str))
    data = c.fetchall()
    conn.close()
    if not data:
        bot.reply_to(message, f"📅 {title} ({date_str}) အတွက် စာရင်းမရှိသေးပါ။")
        return
    response = f"📅 <b>{title} စာရင်း ({date_str})</b>\n"
    total_in = 0
    total_ex = 0
    for row in data:
        icon = "jq" if row[1] == 'Income' else "ed"
        response += f"/{row[0]} - {icon} {row[2]:,.0f} {row[3]}\n"
        if row[1] == 'Income': total_in += row[2]
        else: total_ex += row[2]
    response += f"\n💰 ဝင်: {total_in:,.0f}"
    response += f"\n💸 ထွက်: {total_ex:,.0f}"
    response += f"\n💵 လက်ကျန်: {total_in - total_ex:,.0f}"
    bot.reply_to(message, response, parse_mode="HTML")

# Main Execution
if __name__ == "__main__":
    keep_alive() # Start Flask Server
    print("Bot is running...")
    bot.infinity_polling()
