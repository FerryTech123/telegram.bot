from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
import requests
import base64
import sqlite3
import threading
import os
from flask import Flask, request
from io import BytesIO
from PIL import Image

# ========== 1. PUT YOUR KEYS HERE ==========
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
HF_TOKEN = os.environ.get("HF_TOKEN", "YOUR_HF_TOKEN_HERE") # starts with hf_
YOUR_CHAT_ID = int(os.environ.get("YOUR_CHAT_ID", "0")) # Your Telegram ID from @userinfobot

# ========== 2. HUGGING FACE SETUP ==========
HF_API_URL = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-xl-base-1.0"
headers = {"Authorization": f"Bearer {HF_TOKEN}"}

# ========== 3. DATABASE SETUP ==========
conn = sqlite3.connect('messages.db', check_same_thread=False)
conn.execute('CREATE TABLE IF NOT EXISTS msgs (id INTEGER PRIMARY KEY, name TEXT, message TEXT, time DATETIME DEFAULT CURRENT_TIMESTAMP)')

def save_to_db(name, message):
    conn.execute("INSERT INTO msgs (name, message) VALUES (?,?)", (name, message))
    conn.commit()

# ========== 4. FEATURE 1: /imagine ==========
async def imagine(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prompt = ' '.join(context.args)
    if not prompt:
        await update.message.reply_text("Use: /imagine a dragon flying over Lagos, 4k, detailed")
        return

    await update.message.reply_text("🎨 Generating... 15sec")

    payload = {"inputs": prompt}
    response = requests.post(HF_API_URL, headers=headers, json=payload)

    if response.status_code == 200:
        await update.message.reply_photo(response.content, caption=f"Prompt: {prompt}")
    else:
        await update.message.reply_text(f"Error: {response.json().get('error', 'Model loading, try again')}")

# ========== 5. FEATURE 2: /edit ==========
async def edit_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.photo:
        await update.message.reply_text("Send photo with caption: /edit make it cyberpunk")
        return

    prompt = ' '.join(context.args)
    if not prompt:
        await update.message.reply_text("Tell me what to change. Ex: /edit turn into anime")
        return

    await update.message.reply_text("🖼️ Editing... 30sec")

    photo = await update.message.photo[-1].get_file()
    image_bytes = await photo.download_as_bytearray()
    image_b64 = base64.b64encode(image_bytes).decode()

    payload = {
        "inputs": prompt,
        "parameters": {"image": image_b64, "strength": 0.7}
    }

    response = requests.post(HF_API_URL, headers=headers, json=payload)

    if response.status_code == 200:
        await update.message.reply_photo(response.content, caption=f"Edit: {prompt}")
    else:
        await update.message.reply_text(f"Error: {response.json().get('error', 'Try again')}")

# ========== 6. FEATURE 3: View messages ==========
async def messages_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_user.id)!= str(YOUR_CHAT_ID):
        await update.message.reply_text("Only admin can view messages")
        return

    rows = conn.execute("SELECT id, name, message, time FROM msgs ORDER BY id DESC LIMIT 10").fetchall()
    if not rows:
        await update.message.reply_text("No messages yet")
        return

    text = "📥 Last 10 website messages:\n\n"
    for r in rows:
        text += f"{r[0]}. {r[1]} | {r[3]}\n{r[2]}\n\n"
    await update.message.reply_text(text)

# ========== 7. FLASK WEBHOOK FOR WEBSITE ==========
app = Flask(__name__)

@app.route('/webhook', methods=['POST'])
def receive_message():
    data = request.json
    name = data.get('name', 'Anonymous')
    message = data.get('message', '')

    save_to_db(name, message)

    # Send alert to your Telegram
    text = f"📩 New website message:\n\nName: {name}\nMessage: {message}"
    requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                  json={"chat_id": YOUR_CHAT_ID, "text": text})
    return "OK", 200

@app.route('/')
def home():
    return "Bot is running. Send /start to your bot on Telegram"

def run_flask():
    app.run(host='0.0.0.0', port=8099)

# ========== 8. START BOT + WEB SERVER ==========
def main():
    # Start Flask in background for website webhook
    threading.Thread(target=run_flask, daemon=True).start()

    # Start Telegram bot
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("imagine", imagine))
    application.add_handler(CommandHandler("edit", edit_image))
    application.add_handler(CommandHandler("messages", messages_cmd))
    application.add_handler(CommandHandler("start", lambda u,c: u.message.reply_text("Bot online! Use /imagine or send photo + /edit")))

    print("Bot running...")
    application.run_polling()

if __name__ == '__main__':
    main()
