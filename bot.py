import os
import asyncio
import html
from datetime import datetime, time as dtime

from pytz import timezone
from hijri_converter import Gregorian
from openai import OpenAI
from telegram import Update, Bot
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    MessageHandler,
    ContextTypes,
    filters,
)

# =========================================================
# الإعدادات: لا تحتاج إلى إضافتها في Railway إلا التوكن والمفتاح
# =========================================================
TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

CHANNEL_ID = "@b_water90au"
CHANNEL_URL = "https://t.me/b_water90au"
TIME_ZONE = timezone("Asia/Riyadh")  # توقيت مكة المكرمة
GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

if not TOKEN:
    raise RuntimeError("أضف TELEGRAM_TOKEN في متغيرات Railway.")
if not GROQ_API_KEY:
    raise RuntimeError("أضف GROQ_API_KEY في متغيرات Railway.")

ai_client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)

# =========================================================
# التاريخ والتذييل
# =========================================================
HIJRI_MONTHS = [
    "محرم", "صفر", "ربيع الأول", "ربيع الآخر",
    "جمادى الأولى", "جمادى الآخرة", "رجب", "شعبان",
    "رمضان", "شوال", "ذو القعدة", "ذو الحجة"
]

def get_hijri_date():
    now = datetime.now(TIME_ZONE)
    hijri = Gregorian(now.year, now.month, now.day).to_hijri()
    return f"📅 {hijri.day} {HIJRI_MONTHS[hijri.month - 1]} {hijri.year} هـ"

def footer():
    return (
        f'<a href="{CHANNEL_URL}">•قناة رَيْحَانَةُ المَغْرِبِ الأَوْسَطِ•</a>'
        "\n•صدقة جارية للأخت أم حمزة وعقيدة غ ـفر الله لها• 🖤☝🏻"
    )

# =========================================================
# برومبتات منشورات القناة: بالفصحى كما في المشروع الأصلي
# =========================================================
PROMPTS = {
    "azkar_sabah": (
        "اكتب منشوراً صباحياً قصيراً يحتوي على أحد أذكار الصباح "
        "وفضلها بنبرة إيمانية دافئة. لا تخترع حديثاً أو فضلاً غير ثابت."
    ),
    "stories_sabah": (
        "اكتب قصة إسلامية وعبرة مأثورة ملهمة وقصيرة جداً، "
        "واختمها بعبارة: العبرة من القصة:. لا تنسب قصة أو قولاً "
        "إلى شخص بعينه إن لم تكن النسبة موثوقة."
    ),
    "azkar_masa": (
        "اكتب منشوراً مسائياً قصيراً ومؤثراً يحتوي على أحد أذكار المساء "
        "المأثورة وفضلها. لا تخترع حديثاً أو فضلاً غير ثابت."
    ),
    "stories_masa": (
        "اكتب قصة ملهمة قصيرة جداً من التراث الجزائري القديم "
        "والصالحين في المغرب الأوسط والأندلس مليئة بالعبر والمواعظ. "
        "لا تنسب حكاية أو قولاً إلى شخص بعينه إن لم تكن النسبة موثوقة."
    ),
}

def _sync_generate(prompt_text):
    response = ai_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt_text}],
        temperature=0.7,
    )
    return (response.choices[0].message.content or "").strip()

async def generate_content(prompt_type):
    return await asyncio.to_thread(_sync_generate, PROMPTS[prompt_type])

# =========================================================
# الردود في مجموعة النقاش: دارجة جزائرية بصوت نسائي
# =========================================================
def _sync_group_reply(user_name, user_text):
    system_instruction = """
أنتِ مساعدة افتراضية ذات أسلوب نسائي لطيف، وتجيبين في مجموعة نقاش
قناة إسلامية. تكلمي بلهجة جزائرية دارجة طبيعية ومفهومة كما تتكلم
امرأة جزائرية في حياتها اليومية، من غير تكلف ولا مبالغة في استعمال
الكلمات المحلية. استعملي تعابير جزائرية مناسبة مثل: "واش"، "صح"،
"ربي يبارك"، "إن شاء الله"، و"الله أعلم" عند الحاجة.

خلي الرد محترم وهادئ ومختصر ومفيد، وخاطبي السائل أو السائلة بما
يناسب كلامه. لا تقولي إنك إنسانة حقيقية، ولا تدّعي تجارب شخصية.
في المسائل الشرعية: لا تختلقي آيات أو أحاديث أو أحكاماً، ولا تجزمي
بفتوى إذا كانت المسألة تحتاج إلى عالم مختص؛ وضحي ذلك بلطف.
إذا كان السؤال خارج اختصاصك فقولي بصراحة إنك لا تعرفين.
لا تستخدمي عبارات من نوع "أخي الموحد البطل" أو "أختي الموحدة العفيفة".
أجيبي مباشرة عن السؤال دون مقدمات طويلة.
"""
    full_prompt = (
        f"{system_instruction}\n\n"
        f"اسم صاحب الرسالة: {user_name}\n"
        f"رسالة العضو: {user_text}\n\n"
        "اكتبي الرد باللهجة الجزائرية الدارجة."
    )
    response = ai_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": full_prompt}],
        temperature=0.7,
    )
    return (response.choices[0].message.content or "").strip()

# =========================================================
# إرسال منشورات القناة
# =========================================================
async def send_daily_post(bot: Bot, prompt_type: str, label: str):
    try:
        print(f"📤 تحضير منشور: {label}")
        generated = await generate_content(prompt_type)
        if not generated:
            print(f"⚠️ لم يُنتج Gemini نصاً لمنشور: {label}")
            return

        safe_text = html.escape(generated)
        message = f"{get_hijri_date()}\n\n{safe_text}\n\n{footer()}"
        await bot.send_message(
            chat_id=CHANNEL_ID,
            text=message,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        print(f"✅ تم نشر: {label}")
    except Exception as exc:
        print(f"❌ خطأ في النشر ({label}): {exc}")

async def job_azkar_sabah(context: ContextTypes.DEFAULT_TYPE):
    await send_daily_post(context.bot, "azkar_sabah", "أذكار الصباح")

async def job_stories_sabah(context: ContextTypes.DEFAULT_TYPE):
    await send_daily_post(context.bot, "stories_sabah", "قصة الظهر")

async def job_azkar_masa(context: ContextTypes.DEFAULT_TYPE):
    await send_daily_post(context.bot, "azkar_masa", "أذكار المساء")

async def job_stories_masa(context: ContextTypes.DEFAULT_TYPE):
    await send_daily_post(context.bot, "stories_masa", "قصة الليل")

# =========================================================
# رسالة التعريف: تُرسل عند تشغيل البوت ثم تُثبّت في القناة
# =========================================================
async def send_welcome_intro(bot: Bot):
    intro_text = (
        "📣 <b>مرحباً بكنّ في قناة رَيْحَانَةُ المَغْرِبِ الأَوْسَطِ</b> 📣\n\n"
        "أهلاً وسهلاً بكنّ في رحاب العلم النافع والكلمة الطيبة، "
        "نسأل الله أن يجعل هذه القناة باباً للخير والتذكير، "
        "وأن ينفعنا بما نقرأ ونتعلم.\n\n"
        "⏰ <b>برنامج النشر اليومي بتوقيت مكة المكرمة:</b>\n"
        "☀️ <b>06:00 صباحاً:</b> أذكار الصباح.\n"
        "📖 <b>12:00 ظهراً:</b> قصة إسلامية وعبرة.\n"
        "🌙 <b>05:00 مساءً:</b> أذكار المساء.\n"
        "🌌 <b>10:30 ليلاً:</b> قصة وعبرة من التراث الجزائري والمغرب الأوسط والأندلس.\n\n"
        "💬 <b>التفاعل والأسئلة:</b>\n"
        "يمكنكنّ المشاركة وطرح الأسئلة في مجموعة النقاش المرتبطة بالقناة، "
        "وسيحاول المساعد الإجابة عنها بأدب ووضوح، مع التنبيه إلى الرجوع "
        "لأهل العلم في المسائل التي تحتاج إلى فتوى متخصصة.\n\n"
        "نسأل الله أن يرزقنا الإخلاص والقبول، وأن يجعل ما يُنشر هنا "
        "علماً نافعاً وعملاً صالحاً وأثراً طيباً. 🤲🌿\n\n"
        f"{footer()}"
    )

    try:
        sent = await bot.send_message(
            chat_id=CHANNEL_ID,
            text=intro_text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        await bot.pin_chat_message(
            chat_id=CHANNEL_ID,
            message_id=sent.message_id,
            disable_notification=True,
        )
        print("✅ تم إرسال رسالة التعريف وتثبيتها في القناة.")
    except Exception as exc:
        print(f"❌ تعذر إرسال/تثبيت رسالة التعريف: {exc}")

# =========================================================
# استقبال رسائل مجموعة النقاش فقط
# =========================================================
async def reply_to_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not message.text or not chat or not user:
        return
    if user.is_bot or chat.type not in ("group", "supergroup"):
        return

    # لا يرد إلا داخل مجموعة النقاش المرتبطة بالقناة المحددة.
    try:
        channel = await context.bot.get_chat(CHANNEL_ID)
        linked_group_id = channel.linked_chat_id
        if not linked_group_id or chat.id != linked_group_id:
            return
    except Exception as exc:
        print(f"⚠️ تعذر التحقق من مجموعة النقاش المرتبطة: {exc}")
        return

    try:
        reply = await asyncio.to_thread(
            _sync_group_reply,
            user.first_name or "عضو",
            message.text,
        )
        if reply:
            await message.reply_text(reply)
    except Exception as exc:
        print(f"❌ خطأ في الرد على عضو المجموعة: {exc}")

# =========================================================
# تشغيل الجدولة وإرسال رسالة التعريف
# =========================================================
async def post_init(application: Application):
    jq = application.job_queue

    jq.run_daily(
        job_azkar_sabah,
        time=dtime(6, 0, tzinfo=TIME_ZONE),
        name="azkar_sabah",
    )
    jq.run_daily(
        job_stories_sabah,
        time=dtime(12, 0, tzinfo=TIME_ZONE),
        name="stories_sabah",
    )
    jq.run_daily(
        job_azkar_masa,
        time=dtime(17, 0, tzinfo=TIME_ZONE),
        name="azkar_masa",
    )
    jq.run_daily(
        job_stories_masa,
        time=dtime(22, 30, tzinfo=TIME_ZONE),
        name="stories_masa",
    )

    print("✅ تم تسجيل مواعيد النشر اليومية بتوقيت مكة المكرمة.")
    await send_welcome_intro(application.bot)
    print("🚀 البوت جاهز ويعمل.")

def main():
    print("🚀 بدء تشغيل بوت ريحانة...")
    application = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, reply_to_member)
    )
    application.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
