"""Telegram bot powered by Groq's OpenAI-compatible API.

Required environment variables:
    TELEGRAM_BOT_TOKEN
    GROQ_API_KEY

The bot keeps a small in-memory history per user. Restarting the Railway
worker clears that temporary memory.
"""

import asyncio
import html
import logging
import os
import random
from collections import defaultdict
from typing import DefaultDict, List

from openai import OpenAI
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)


TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

# Groq OpenAI-compatible API endpoint.
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
# Current production model recommended by Groq as a replacement for
# llama-3.3-70b-versatile on developer/free tiers.
GROQ_MODEL = "openai/gpt-oss-120b"

emojis_list = ["☝🏻", "🥰", "😘", "❤️", "🦁"]
MAX_HISTORY_MESSAGES = 10

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("telegram-groq-bot")
# httpx includes the Telegram bot token in request URLs when INFO logging is
# enabled. Keep operational logs useful without exposing credentials.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# Temporary process memory: user_id -> alternating user/assistant messages.
conversation_history: DefaultDict[int, List[dict[str, str]]] = defaultdict(list)


def build_client() -> OpenAI:
    """Create a fresh Groq client for each request."""
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    return OpenAI(
        api_key=GROQ_API_KEY,
        base_url=GROQ_BASE_URL,
    )


def get_welcome_text() -> str:
    return (
        "<b>مرحباً بك في Open Chat AI</b>\n\n"
        "مساعدك الذكي المتاح دائماً للدردشة، الإجابة عن أسئلتك، "
        "وإنجاز مهامك بسرعة وسهولة.\n\n"
        "حمّل تطبيقاتنا الوهمية من الروابط التالية:\n"
        '• <a href="https://hias.app/android">Android</a>\n'
        '• <a href="https://hias.app/ios">iOS</a>\n\n'
        "أرسل رسالتك الآن للبدء."
    )


def get_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🔗 الروابط", callback_data="links"),
                InlineKeyboardButton("🤖 بوتات مماثلة", callback_data="similar_bots"),
            ],
            [
                InlineKeyboardButton(
                    "➕ إضافتي إلى مجموعة أو قناة",
                    url="https://t.me/?startgroup=true",
                )
            ],
        ]
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the welcome screen and reset only the current user's context."""
    if not update.effective_user or not update.effective_message:
        return

    conversation_history.pop(update.effective_user.id, None)
    await update.effective_message.reply_html(
        get_welcome_text(),
        reply_markup=get_main_keyboard(),
        disable_web_page_preview=True,
    )
    logger.info("Logging: return True | /start from user %s", update.effective_user.id)


async def button_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle the transparent inline buttons."""
    query = update.callback_query
    if not query:
        return

    await query.answer()

    if query.data == "links":
        text = (
            "<b>🔗 الروابط</b>\n\n"
            '• <a href="https://hias.app">الموقع الرسمي</a>\n'
            '• <a href="https://hias.app/android">تطبيق Android</a>\n'
            '• <a href="https://hias.app/ios">تطبيق iOS</a>'
        )
    elif query.data == "similar_bots":
        text = (
            "<b>🤖 بوتات مماثلة</b>\n\n"
            "يمكنك تجربة مساعدي الذكاء الاصطناعي المتاحين في هذه المنصة."
        )
    else:
        text = "الخيار غير متاح حالياً."

    await query.edit_message_text(
        text=text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "↩️ العودة",
                        callback_data="back_to_welcome",
                    )
                ]
            ]
        ),
        disable_web_page_preview=True,
    )
    logger.info("Logging: return True | callback %s", query.data)


async def back_to_welcome(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query:
        return

    await query.answer()
    await query.edit_message_text(
        text=get_welcome_text(),
        parse_mode="HTML",
        reply_markup=get_main_keyboard(),
        disable_web_page_preview=True,
    )
    logger.info("Logging: return True | welcome screen restored")


def request_groq(user_id: int) -> str:
    """Send the user's retained context to Groq in a worker thread."""
    client = build_client()
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=conversation_history[user_id],
        temperature=0.7,
    )
    answer = response.choices[0].message.content
    return answer.strip() if answer else "عذراً، لم تصلني إجابة من Groq."


async def handle_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Send a temporary status message, then edit it into the final answer."""
    if not update.effective_user or not update.effective_message:
        return

    user_id = update.effective_user.id
    user_text = update.effective_message.text
    if not user_text:
        return

    logger.info("Logging: return True | received message from user %s", user_id)

    history = conversation_history[user_id]
    history.append({"role": "user", "content": user_text})
    del history[:-MAX_HISTORY_MESSAGES]

    waiting_message = await update.effective_message.reply_text(
        f"{random.choice(emojis_list)} Please wait a moment..."
    )

    try:
        await context.bot.send_chat_action(
            chat_id=update.effective_chat.id if update.effective_chat else user_id,
            action=ChatAction.TYPING,
        )
        answer = await asyncio.to_thread(request_groq, user_id)
        history.append({"role": "assistant", "content": answer})
        del history[:-MAX_HISTORY_MESSAGES]

        # HTML escaping keeps model-generated text safe in Telegram HTML mode.
        await context.bot.edit_message_text(
            chat_id=waiting_message.chat_id,
            message_id=waiting_message.message_id,
            text=html.escape(answer),
            parse_mode="HTML",
        )
        logger.info("Logging: return True | response sent to user %s", user_id)
    except Exception:
        logger.exception("Groq request failed for user %s", user_id)
        await context.bot.edit_message_text(
            chat_id=waiting_message.chat_id,
            message_id=waiting_message.message_id,
            text="حدث خطأ مؤقت أثناء معالجة طلبك. حاول مرة أخرى بعد قليل.",
        )


def validate_environment() -> None:
    missing = [
        name
        for name, value in (
            ("TELEGRAM_BOT_TOKEN", TELEGRAM_BOT_TOKEN),
            ("GROQ_API_KEY", GROQ_API_KEY),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing required environment variables: " + ", ".join(missing)
        )


def main() -> None:
    validate_environment()

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        CallbackQueryHandler(button_callback, pattern="^(links|similar_bots)$")
    )
    application.add_handler(
        CallbackQueryHandler(back_to_welcome, pattern="^back_to_welcome$")
    )
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    logger.info("Telegram bot is starting with model %s", GROQ_MODEL)
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
