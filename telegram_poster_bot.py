import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.default import DefaultBotProperties

# --- настройки ---
TOKEN = "8365916548:AAGK-fpHI_eqNfh7c8JUjlhoFqYXfqsO0Wg"   # твой токен от BotFather
CHANNEL_ID = -1002354238502    # замени на id своего канала
ADMIN_ID = 5419391139           # замени на свой Telegram ID (юзер id, не username!)

# --- логирование ---
logging.basicConfig(level=logging.INFO)

# --- инициализация ---
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()

# --- хранилище постов ---
posts = []  # список словарей {text, time, ttl}
tasks = []  # список asyncio.Task

# --- клавиатура ---
def main_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить пост", callback_data="add_post")
    kb.button(text="📋 Список постов", callback_data="list_posts")
    kb.button(text="🗑 Удалить все", callback_data="delete_all")
    kb.adjust(1)
    return kb.as_markup()

# --- команда /start ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    if message.from_user.id == ADMIN_ID:
        await message.answer("Меню управления:", reply_markup=main_kb())
    else:
        await message.answer("Нет доступа 🙃")

# --- добавить пост ---
@dp.callback_query(lambda c: c.data == "add_post")
async def add_post(cb: types.CallbackQuery):
    await cb.message.answer("✍ Введи текст поста:")
    dp.message.register(step_text)
    await cb.answer()

async def step_text(message: types.Message):
    message.conf["post"] = {"text": message.text}
    await message.answer("🕒 Укажи время публикации (в формате HH:MM):")
    dp.message.unregister(step_text)
    dp.message.register(step_time, conf=message.conf)

async def step_time(message: types.Message, conf):
    try:
        pub_time = datetime.strptime(message.text, "%H:%M").time()
    except ValueError:
        await message.answer("⚠️ Неверный формат. Введи снова в формате HH:MM")
        return
    conf["post"]["time"] = pub_time
    await message.answer("⌛ Через сколько секунд удалить пост? (0 = не удалять)")
    dp.message.unregister(step_time)
    dp.message.register(step_ttl, conf=conf)

async def step_ttl(message: types.Message, conf):
    try:
        ttl = int(message.text)
    except ValueError:
        await message.answer("⚠️ Введи число (секунды)")
        return
    conf["post"]["ttl"] = ttl

    post = conf["post"]
    posts.append(post)

    # создаём задачу автопостинга
    task = asyncio.create_task(schedule_post(post))
    tasks.append(task)

    await message.answer(
        f"✅ Пост добавлен:\n\n"
        f"<b>{post['text']}</b>\n"
        f"🕒 Время: {post['time'].strftime('%H:%M')}\n"
        f"⌛ Удалить через: {ttl} сек",
        reply_markup=main_kb()
    )
    dp.message.unregister(step_ttl)

# --- показать список постов ---
@dp.callback_query(lambda c: c.data == "list_posts")
async def list_posts(cb: types.CallbackQuery):
    if not posts:
        await cb.message.edit_text("📭 Список пуст", reply_markup=main_kb())
        return
    text = "📋 Запланированные посты:\n\n"
    for i, p in enumerate(posts, 1):
        text += f"{i}. {p['text'][:30]}... ⏰ {p['time'].strftime('%H:%M')} (удаление {p['ttl']} сек)\n"
    await cb.message.edit_text(text, reply_markup=main_kb())
    await cb.answer()

# --- удалить все ---
@dp.callback_query(lambda c: c.data == "delete_all")
async def delete_all(cb: types.CallbackQuery):
    posts.clear()
    for t in tasks:
        t.cancel()
    tasks.clear()
    await cb.message.edit_text("🗑 Все посты удалены!", reply_markup=main_kb())
    await cb.answer()

# --- планировщик ---
async def schedule_post(post):
    while True:
        now = datetime.now()
        target = datetime.combine(now.date(), post["time"])
        if target < now:  # если время прошло, переносим на завтра
            target += timedelta(days=1)
        wait_time = (target - now).total_seconds()
        await asyncio.sleep(wait_time)

        # отправка поста
        msg = await bot.send_message(CHANNEL_ID, post["text"])

        # удаление (если ttl > 0)
        if post["ttl"] > 0:
            await asyncio.sleep(post["ttl"])
            try:
                await bot.delete_message(CHANNEL_ID, msg.message_id)
            except Exception as e:
                logging.warning(f"Не удалось удалить сообщение: {e}")

# --- запуск ---
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
