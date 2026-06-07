import os
import json
import asyncio
import logging
from datetime import datetime, timedelta
from telegram import Update, WebAppInfo, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ── Config ──
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "https://teacher-khurshid.github.io/savings-planner/")
REMINDERS_FILE = "reminders.json"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Reminder Storage ──
def load_reminders():
    try:
        with open(REMINDERS_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_reminders(data):
    with open(REMINDERS_FILE, "w") as f:
        json.dump(data, f, indent=2)

# ── Bot Handlers ──
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Open Savings Planner", web_app=WebAppInfo(url=WEBAPP_URL))]
    ])
    await update.message.reply_text(
        "👋 Welcome to your *Savings Planner*\\!\n\n"
        "Tap the button below to open your planner\\.\n"
        "I'll send you reminders about your goals\\.",
        parse_mode="MarkdownV2",
        reply_markup=keyboard
    )

async def handle_web_app_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive reminder data from Mini App."""
    try:
        data = json.loads(update.effective_message.web_app_data.data)
        if data.get("type") == "reminders":
            user_id = str(update.effective_user.id)
            reminders = load_reminders()
            reminders[user_id] = {
                "goals": data["data"],
                "chat_id": update.effective_chat.id,
                "updated": datetime.now().isoformat()
            }
            save_reminders(reminders)
            await update.message.reply_text("✅ Reminders updated!")
    except Exception as e:
        logger.error(f"Error handling web app data: {e}")

# ── Reminder Job ──
async def send_reminders(context: ContextTypes.DEFAULT_TYPE):
    """Check and send reminders."""
    reminders = load_reminders()
    today = datetime.now().date()

    for user_id, user_data in reminders.items():
        chat_id = user_data.get("chat_id")
        if not chat_id:
            continue

        for goal in user_data.get("goals", []):
            if goal.get("reminder") == "none":
                continue

            deadline = datetime.strptime(goal["deadline"], "%Y-%m-%d").date()
            days_left = (deadline - today).days
            should_remind = False

            if goal["reminder"] == "daily":
                should_remind = True
            elif goal["reminder"] == "weekly" and today.weekday() == 0:  # Monday
                should_remind = True
            elif goal["reminder"] == "monthly" and today.day == 1:
                should_remind = True

            # Always remind if 3 days or less
            if 0 <= days_left <= 3:
                should_remind = True

            if should_remind:
                remaining = goal["target"] - goal["saved"]
                sym = "$" if goal["currency"] == "USD" else ""
                suffix = " soʻm" if goal["currency"] == "UZS" else ""
                pct = min(100, round(goal["saved"] / goal["target"] * 100)) if goal["target"] > 0 else 0

                # Build progress bar
                filled = pct // 10
                bar = "█" * filled + "░" * (10 - filled)

                if days_left > 0:
                    daily_needed = remaining / days_left
                    daily_text = f"\n💡 Save ~{sym}{daily_needed:,.0f}{suffix}/day to reach it"
                elif days_left == 0:
                    daily_text = "\n⚡ Today is the deadline!"
                else:
                    daily_text = f"\n⚠️ {abs(days_left)} days overdue"

                msg = (
                    f"📌 *{goal['name']}*\n"
                    f"💰 {sym}{goal['saved']:,}{suffix} / {sym}{goal['target']:,}{suffix}\n"
                    f"[{bar}] {pct}%\n"
                    f"📅 {days_left} days left"
                    f"{daily_text}"
                )

                try:
                    keyboard = InlineKeyboardMarkup([
                        [InlineKeyboardButton("📊 Open Planner", web_app=WebAppInfo(url=WEBAPP_URL))]
                    ])
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=msg,
                        parse_mode="Markdown",
                        reply_markup=keyboard
                    )
                except Exception as e:
                    logger.error(f"Failed to send reminder to {chat_id}: {e}")

# ── Main ──
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_web_app_data))

    # Schedule reminders every day at 9:00 AM (UTC+5 for Tashkent = 4:00 UTC)
    job_queue = app.job_queue
    job_queue.run_daily(
        send_reminders,
        time=datetime.strptime("04:00", "%H:%M").time(),
        name="daily_reminders"
    )

    logger.info("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
