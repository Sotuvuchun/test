import io
import os
import asyncio
import time
from datetime import datetime, date
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
)
from aiogram.utils import executor
from keep_alive import keep_alive
from database import (
    init_db,
    add_user,
    get_user_count,
    get_kino_by_code,
    get_all_codes,
    delete_kino_code,
    get_code_stat,
    increment_stat,
    get_all_user_ids,
    update_anime_code,
    get_today_users,
    add_anime,
    add_part_to_anime,
    search_anime_by_title,
    delete_part_from_anime,
    get_all_admins,
    add_admin as db_add_admin,
    remove_admin as db_remove_admin,
    get_required_channels,
    get_main_channels,
    add_channel as db_add_channel,
    delete_channel as db_delete_channel,
    get_user_request_status,
    add_user_request
)

# === YUKLAMALAR ===
load_dotenv()
keep_alive()
API_TOKEN = os.getenv("API_TOKEN", "8257029122:AAEaZFGhcNlyQBh4UYkT9LO7_nbz-yNHfsY")
BOT_USERNAME = os.getenv("BOT_USERNAME", "NEV_3D_ANIMELARbot")

bot = Bot(token=API_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(bot, storage=storage)

START_ADMINS = [6486825926, 6660447004]
ADMINS = set(START_ADMINS)
BOT_ACTIVE = True

# === KEYBOARDS ===
def edit_menu_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("📋 Nomi tahrirlash", "➕ Qism qo‘shish")
    kb.add("➖ Qismni o‘chirish", "🔙 Ortga")
    return kb

def admin_menu_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("➕ Admin qo‘shish")
    kb.add("➖ Admin o‘chirish")
    kb.add("👥 Adminlar ro‘yxati")
    kb.add("⬅️ Ortga")
    return kb

def admin_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
    kb.add("📡 Kanal boshqaruvi")
    kb.add("❌ Kodni o‘chirish", "➕ Anime qo‘shish", "✏️ Kodni tahrirlash")
    kb.add("📄 Kodlar ro‘yxati", "📈 Kod statistikasi", "📊 Statistika")
    kb.add("👥 Adminlar", "📢 Habar yuborish", "📤 Post qilish")
    kb.add("🤖 Bot holati")
    return kb

def control_keyboard():
    return ReplyKeyboardMarkup(resize_keyboard=True).add("📡 Boshqarish")

async def send_admin_panel(message: types.Message):
    await message.answer("👮‍♂️ Admin panel:", reply_markup=admin_keyboard())

# === HOLATLAR ===
class AdminStates(StatesGroup):
    waiting_for_kino_data = State()
    waiting_for_delete_code = State()
    waiting_for_stat_code = State()
    waiting_for_broadcast_data = State()
    waiting_for_admin_id = State()
    waiting_for_remove_id = State()

class AdminReplyStates(StatesGroup):
    waiting_for_reply_message = State()

class EditAnimeStates(StatesGroup):
    waiting_for_code = State()
    menu = State()
    waiting_for_new_title = State()
    waiting_for_new_part = State()
    waiting_for_part_delete = State()

class UserStates(StatesGroup):
    waiting_for_admin_message = State()

class SearchStates(StatesGroup):
    waiting_for_anime_name = State()

class PostStates(StatesGroup):
    waiting_for_code = State()

class AddAnimeStates(StatesGroup):
    waiting_for_code = State()
    waiting_for_title = State()
    waiting_for_genre = State()
    waiting_for_season = State()
    waiting_for_quality = State()
    waiting_for_channel_name = State()
    waiting_for_dubbed_by = State()
    waiting_for_total_parts = State()
    waiting_for_poster = State()
    waiting_for_parts = State()

class ChannelAddStates(StatesGroup):
    waiting_for_type = State()
    waiting_for_method = State()
    waiting_for_forward = State()
    waiting_for_invite_link = State()

# === OBUNA TEKSHIRISH (FAQAT DBDAN) ===
async def get_unsubscribed_channels(user_id):
    unsubscribed = []
    required_channels = await get_required_channels()
    for channel_id, invite_link, join_method in required_channels:
        try:
            member = await bot.get_chat_member(channel_id, user_id)
            if member.status in ["member", "administrator", "creator"]:
                continue
            if join_method == "request":
                status = await get_user_request_status(user_id, channel_id)
                if status in ("approved", "pending"):
                    continue
            unsubscribed.append((channel_id, invite_link, join_method))
        except Exception as e:
            print(f"❗ Obuna tekshirishda xatolik: {channel_id} -> {e}")
            unsubscribed.append((channel_id, invite_link, join_method))
    return unsubscribed

# === OBUNA BO‘LMAGANLAR MARKUP ===
async def make_unsubscribed_markup(user_id, code):
    unsubscribed = await get_unsubscribed_channels(user_id)
    markup = InlineKeyboardMarkup(row_width=1)
    for channel_id, invite_link, join_method in unsubscribed:
        try:
            chat = await bot.get_chat(channel_id)
            if join_method == "request":
                markup.add(
                    InlineKeyboardButton(f"📩 {chat.title}ga so'rov yuborish", callback_data=f"request_join:{channel_id}:{code}")
                )
            else:
                markup.add(
                    InlineKeyboardButton(f"➕ {chat.title}", url=invite_link)
                )
        except Exception as e:
            print(f"❗ Kanal tugmasini yaratishda xatolik: {channel_id} -> {e}")
    markup.add(InlineKeyboardButton("✅ Tekshirish", callback_data=f"checksub:{code}"))
    return markup

# === SO'ROV YUBORISH CALLBACK ===
@dp.callback_query_handler(lambda c: c.data.startswith("request_join:"))
async def handle_request_join(callback: CallbackQuery):
    _, channel_id_str, code = callback.data.split(":")
    channel_id = int(channel_id_str)
    user_id = callback.from_user.id
    await add_user_request(user_id, channel_id)
    await callback.message.edit_text(
        "📨 So'rovingiz adminlarga yuborildi. Tasdiqlanishini kuting.",
        reply_markup=InlineKeyboardMarkup().add(
            InlineKeyboardButton("✅ Tekshirish", callback_data=f"checksub:{code}")
        )
    )
    await callback.answer("So'rov yuborildi!")

# === /start HANDLER ===
@dp.message_handler(commands=['start'])
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    await add_user(user_id)
    args = message.get_args()
    if args and args.isdigit():
        code = args
        if not BOT_ACTIVE and user_id not in ADMINS:
            await message.answer("📴 Bot hozircha o'chirilgan.")
            return
        await increment_stat(code, "init")
        await increment_stat(code, "searched")
        unsubscribed = await get_unsubscribed_channels(user_id)
        if unsubscribed:
            markup = await make_unsubscribed_markup(user_id, code)
            await message.answer(
                "❗ Animeni olishdan oldin quyidagi kanal(lar)ga obuna bo‘ling:",
                reply_markup=markup
            )
        else:
            await send_reklama_post(user_id, code)
            await increment_stat(code, "viewed")
        return

    if user_id in ADMINS:
        await send_admin_panel(message)
    else:
        if not BOT_ACTIVE:
            await message.answer("📴 Bot hozircha o'chirilgan.")
        else:
            kb = ReplyKeyboardMarkup(resize_keyboard=True)
            kb.add(KeyboardButton("🔍 Anime qidirish"))
            kb.add(KeyboardButton("🎞 Barcha animelar"), KeyboardButton("✉️ Admin bilan bog‘lanish"))
            await message.answer("✨", reply_markup=kb)

# === TEKSHIRUV CALLBACK ===
@dp.callback_query_handler(lambda c: c.data.startswith("checksub:"))
async def check_subscription_callback(call: CallbackQuery):
    code = call.data.split(":")[1]
    unsubscribed = await get_unsubscribed_channels(call.from_user.id)
    if unsubscribed:
        markup = InlineKeyboardMarkup(row_width=1)
        for channel_id, invite_link, join_method in unsubscribed:
            try:
                chat = await bot.get_chat(channel_id)
                if join_method == "request":
                    markup.add(
                        InlineKeyboardButton(f"📩 {chat.title}ga so'rov yuborish", callback_data=f"request_join:{channel_id}:{code}")
                    )
                else:
                    markup.add(
                        InlineKeyboardButton(f"➕ {chat.title}", url=invite_link)
                    )
            except Exception as e:
                print(f"❗ Kanal tugmasini qayta yaratishda xatolik: {channel_id} -> {e}")
        markup.add(InlineKeyboardButton("✅ Yana tekshirish", callback_data=f"checksub:{code}"))
        await call.message.edit_text("❗ Hali ham obuna bo‘lmagan kanal(lar):", reply_markup=markup)
    else:
        await call.message.delete()
        await send_reklama_post(call.from_user.id, code)
        await increment_stat(code, "searched")

# === 📡 KANAL BOSHQARUVI MENYUSI ===
@dp.message_handler(lambda m: m.text == "📡 Kanal boshqaruvi")
async def kanal_boshqaruvi(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        return
    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton("🔗 Majburiy obuna", callback_data="channel_type:sub"),
        InlineKeyboardButton("📌 Asosiy kanallar", callback_data="channel_type:main")
    )
    await message.answer("📡 Qaysi kanal turini boshqarasiz?", reply_markup=kb)

@dp.callback_query_handler(lambda c: c.data.startswith("channel_type:"))
async def select_channel_type(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMINS:
        await callback.answer("🚫 Sizga ruxsat yo‘q.", show_alert=True)
        return
    ctype = callback.data.split(":")[1]
    await state.update_data(channel_type=ctype)
    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton("➕ Kanal qo‘shish", callback_data="action:add"),
        InlineKeyboardButton("📋 Kanal ro‘yxati", callback_data="action:list")
    )
    kb.add(
        InlineKeyboardButton("❌ Kanal o‘chirish", callback_data="action:delete"),
        InlineKeyboardButton("⬅️ Orqaga", callback_data="action:back")
    )
    text = "📡 Majburiy obuna kanallari menyusi:" if ctype == "sub" else "📌 Asosiy kanallar menyusi:"
    await callback.message.edit_text(text, reply_markup=kb)

@dp.callback_query_handler(lambda c: c.data.startswith("action:"))
async def channel_actions(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMINS:
        await callback.answer("🚫 Sizga ruxsat yo‘q.", show_alert=True)
        return
    action = callback.data.split(":")[1]
    data = await state.get_data()
    ctype = data.get("channel_type")
    if not ctype:
        await callback.answer("❗ Avval kanal turini tanlang.", show_alert=True)
        return

    if action == "add":
        await ChannelAddStates.waiting_for_type.set()
        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton("🔓 Ochiq", callback_data="chan_method:open"),
            InlineKeyboardButton("🔒 Mahfiy", callback_data="chan_method:private"),
            InlineKeyboardButton("📩 So'rovli", callback_data="chan_method:request")
        )
        await callback.message.edit_text("Majburiy obuna turi:", reply_markup=kb)
    elif action == "list":
        channels = await get_required_channels() if ctype == "sub" else [(ch, "", "") for ch in await get_main_channels()]
        if not channels:
            await callback.message.edit_text("📭 Hali kanal yo‘q.")
        else:
            text = "📋 Majburiy obuna:\n" if ctype == "sub" else "📌 Asosiy kanallar:\n"
            for i, (cid, link, method) in enumerate(channels, 1):
                text += f"{i}. 🆔 {cid}\n"
            await callback.message.edit_text(text)
    elif action == "delete":
        channels = await get_required_channels() if ctype == "sub" else [(ch, "", "") for ch in await get_main_channels()]
        if not channels:
            await callback.message.edit_text("📭 Hali kanal yo‘q.")
            return
        kb = InlineKeyboardMarkup()
        for cid, _, _ in channels:
            kb.add(InlineKeyboardButton(f"O‘chirish: {cid}", callback_data=f"del_chan:{cid}"))
        kb.add(InlineKeyboardButton("⬅️ Orqaga", callback_data="action:back"))
        await callback.message.edit_text("❌ Qaysi kanalni o‘chirmoqchisiz?", reply_markup=kb)
    elif action == "back":
        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton("🔗 Majburiy obuna", callback_data="channel_type:sub"),
            InlineKeyboardButton("📌 Asosiy kanallar", callback_data="channel_type:main")
        )
        await callback.message.edit_text("📡 Qaysi kanal turini boshqarasiz?", reply_markup=kb)

# === KANAL TURINI TANLASH ===
@dp.callback_query_handler(lambda c: c.data.startswith("chan_method:"), state=ChannelAddStates.waiting_for_type)
async def select_join_method(callback: types.CallbackQuery, state: FSMContext):
    method = callback.data.split(":")[1]
    data = await state.get_data()
    chan_type = data.get("channel_type", "required")
    await state.update_data(join_method=method, channel_type=chan_type)
    if method == "request":
        await callback.message.edit_text("📩 So'rovli kanal uchun quyidagi xabarni kanaldan forward qiling:")
        await ChannelAddStates.waiting_for_forward.set()
    elif method == "private":
        await callback.message.edit_text("🔗 Mahfiy kanal havolasini yuboring (https://t.me/...):")
        await ChannelAddStates.waiting_for_invite_link.set()
    else:
        await callback.message.edit_text("🔓 Ochiq kanal uchun quyidagi xabarni kanaldan forward qiling:")
        await ChannelAddStates.waiting_for_forward.set()

# === FORWARD QILINGAN XABARDAN ID OLISH ===
@dp.message_handler(content_types=types.ContentTypes.ANY, state=ChannelAddStates.waiting_for_forward)
async def handle_forwarded_message(message: types.Message, state: FSMContext):
    if not message.forward_from_chat or message.forward_from_chat.type != "channel":
        await message.answer("❗ Faqat **kanaldan forward qilingan xabar** qabul qilinadi.")
        return

    channel_id = message.forward_from_chat.id
    title = message.forward_from_chat.title or "Noma'lum"
    data = await state.get_data()
    chan_type = data.get("channel_type", "required")
    join_method = data.get("join_method", "open")

    try:
        bot_info = await bot.me
        member = await bot.get_chat_member(channel_id, bot_info.id)
        if member.status not in ("administrator", "creator"):
            await message.answer("❗ Bot kanalda admin emas. Avval admin qiling!")
            return
    except Exception as e:
        await message.answer("❗ Bot kanalga kirish huquqiga ega emas.")
        return

    invite_link = None
    if join_method in ("open", "private"):
        try:
            chat = await bot.get_chat(channel_id)
            invite_link = chat.invite_link
        except:
            pass

    await db_add_channel(channel_id, title, invite_link, chan_type, join_method)
    await message.answer(f"✅ Kanal qo'shildi!\nID: {channel_id}\nTur: {chan_type} / {join_method}")
    await state.finish()

# === MAHFIY HAVOLA QABUL QILISH ===
@dp.message_handler(state=ChannelAddStates.waiting_for_invite_link)
async def handle_invite_link(message: types.Message, state: FSMContext):
    link = message.text.strip()
    if not link.startswith(("http://", "https://t.me/")):
        await message.answer("❗ To'g'ri Telegram havolasini yuboring.")
        return
    await state.update_data(invite_link=link)
    await message.answer("Endi kanaldan bitta xabarni forward qiling (ID olish uchun):")
    await ChannelAddStates.waiting_for_forward.set()

# === KANALNI O'CHIRISH ===
@dp.callback_query_handler(lambda c: c.data.startswith("del_chan:"))
async def delete_channel(callback: types.CallbackQuery):
    if callback.from_user.id not in ADMINS:
        await callback.answer("🚫 Sizga ruxsat yo‘q.", show_alert=True)
        return
    channel_id = int(callback.data.split(":")[1])
    await db_delete_channel(channel_id)
    await callback.answer("✅ Kanal o‘chirildi!")

# === 👥 Adminlar menyusi ===
@dp.message_handler(lambda m: m.text == "👥 Adminlar")
async def open_admins_menu(message: types.Message):
    if message.from_user.id not in START_ADMINS:
        return  # ❌ RAMda yangi qo‘shilgan adminlar kira olmaydi
    
    await message.answer("👥 Adminlarni boshqarish menyusi:", reply_markup=admin_menu_keyboard())

@dp.message_handler(lambda m: m.text == "➕ Admin qo‘shish")
async def start_add_admin(message: types.Message):
    if message.from_user.id not in ADMINS:
        return
    await message.answer("Yangi adminning Telegram ID raqamini yuboring:", reply_markup=control_keyboard())
    await AdminStates.waiting_for_admin_id.set()

@dp.message_handler(state=AdminStates.waiting_for_admin_id)
async def add_admin_process(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        await message.answer("Sizda bu huquq yo'q.")
        await state.finish()
        return

    text = message.text.strip()
    if text == "📡 Boshqarish" or text == "⬅️ Ortga":
        await state.finish()
        await send_admin_panel(message)
        return

    if not text.isdigit():
        await message.answer("❗ Faqat raqam yuboring (Telegram user ID).", reply_markup=control_keyboard())
        return

    new_admin_id = int(text)
    if new_admin_id in ADMINS:
        await message.answer("ℹ️ Bu foydalanuvchi allaqachon admin.", reply_markup=admin_keyboard())
        await state.finish()
        return

    ADMINS.add(new_admin_id)
    await message.answer(f"✅ <code>{new_admin_id}</code> admin sifatida qo‘shildi.", parse_mode="HTML", reply_markup=control_keyboard())
    try:
        await bot.send_message(new_admin_id, "✅ Siz botga admin sifatida qo‘shildingiz.")
    except:
        pass
    await state.finish()

# === Adminlar ro‘yxatini ko‘rsatish ===
@dp.message_handler(lambda m: m.text == "👥 Adminlar ro‘yxati")
async def show_admins(message: types.Message):
    if message.from_user.id not in ADMINS:
        return  # ❌ oddiy foydalanuvchi ishlata olmaydi

    if not ADMINS:
        await message.answer("ℹ️ Hozircha adminlar yo‘q.")
        return

    admins_list = "\n".join([f"• <code>{a}</code>" for a in sorted(ADMINS)])
    await message.answer(
        f"👥 Hozirgi adminlar:\n\n{admins_list}",
        parse_mode="HTML",
    )


# === Admin o‘chirish ===
@dp.message_handler(lambda m: m.text == "➖ Admin o‘chirish")
async def start_remove_admin(message: types.Message):
    if message.from_user.id not in ADMINS:
        return
    await message.answer("O'chirish uchun admin ID raqamini yuboring:", reply_markup=control_keyboard())
    await AdminStates.waiting_for_remove_id.set()

@dp.message_handler(state=AdminStates.waiting_for_remove_id)
async def remove_admin_process(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        await message.answer("Sizda bu huquq yo'q.")
        await state.finish()
        return

    text = message.text.strip()
    if text == "📡 Boshqarish" or text == "⬅️ Ortga":
        await state.finish()
        await send_admin_panel(message)
        return  # ✅ faqat shart bajarilsa qaytadi

    if not text.isdigit():
        await message.answer("❗ Faqat raqam yuboring (Telegram user ID).", reply_markup=control_keyboard())
        await state.finish()
        return

    remove_id = int(text)
    if remove_id not in ADMINS:
        await message.answer("ℹ️ Bu ID ro‘yxatda yo‘q.", reply_markup=control_keyboard())
    else:
        ADMINS.remove(remove_id)
        await message.answer(
            f"✅ <code>{remove_id}</code> admin ro‘yxatidan o‘chirildi.",
            parse_mode="HTML",
            reply_markup=control_keyboard()  # ✅ tugma ham qo'shildi
        )
    await state.finish()

# === ⬅️ Ortga tugmasi ===
@dp.message_handler(lambda m: m.text == "⬅️ Ortga")
async def back_to_admin_panel(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        return  # ❌ oddiy foydalanuvchi kira olmaydi

    await state.finish()  # agar orada state ochilgan bo‘lsa yopiladi
    await send_admin_panel(message)  # qaytib admin panelni chiqaradi


# === Kod statistikasi ===
@dp.message_handler(lambda m: m.text == "📈 Kod statistikasi" and m.from_user.id in ADMINS)
async def ask_stat_code(message: types.Message):
    await AdminStates.waiting_for_stat_code.set()
    await message.answer("📥 Kod raqamini yuboring:", reply_markup=control_keyboard())


@dp.message_handler(state=AdminStates.waiting_for_stat_code)
async def show_code_stat(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        await state.finish()
        await send_admin_panel(message)
        return
    if message.text == "📡 Boshqarish":
            await state.finish()
            await send_admin_panel(message)
            return
    code = message.text.strip()
    if not code:
        await message.answer("❗ Kod yuboring.", reply_markup=control_keyboard())
        return

    stat = await get_code_stat(code)
    await state.finish()  # faqat oxirida tugatamiz

    if not stat:
        await message.answer("❗ Bunday kod statistikasi topilmadi.", reply_markup=control_keyboard())
        await send_admin_panel(message)
        return

    await message.answer(
        f"📊 <b>{code} statistikasi:</b>\n"
        f"🔍 Qidirilgan: <b>{stat['searched']}</b>\n",
        parse_mode="HTML"
    )

    # Statistikani ko‘rsatib bo‘lgach, admin panel qaytadi
    await send_admin_panel(message)


# === Kodni tahrirlash (ANIME) ===
@dp.message_handler(lambda m: m.text == "✏️ Kodni tahrirlash", user_id=ADMINS)
async def edit_anime_start(message: types.Message):
    await EditAnimeStates.waiting_for_code.set()
    await message.answer(
        "📝 Qaysi anime KODini tahrirlamoqchisiz?",
        reply_markup=control_keyboard()   # 🔹 Boshqarish tugmasi chiqadi
    )

@dp.message_handler(state=EditAnimeStates.waiting_for_code, user_id=ADMINS)
async def edit_anime_code(message: types.Message, state: FSMContext):
    # 🔹 Agar admin "📡 Boshqarish" tugmasini bossa
    if message.text == "📡 Boshqarish":
        await state.finish()
        await send_admin_panel(message)
        return

    code = message.text.strip()
    anime = await get_kino_by_code(code)
    if not anime:
        await message.answer(
            "❌ Bunday kod topilmadi.",
            reply_markup=control_keyboard()
        )
        return

    await state.update_data(code=code)
    await EditAnimeStates.menu.set()
    await message.answer(
        f"🔎 Kod: {code}\n📌 Nomi: {anime['title']}\n\nTahrirlash turini tanlang:",
        reply_markup=edit_menu_keyboard()
    )

# === Nomi tahrirlash ===
@dp.message_handler(lambda m: m.text.startswith("📋"), state=EditAnimeStates.menu)
async def edit_title_start(message: types.Message, state: FSMContext):
    await EditAnimeStates.waiting_for_new_title.set()
    await message.answer("📝 Yangi nomni kiriting:")

@dp.message_handler(state=EditAnimeStates.waiting_for_new_title)
async def edit_title_finish(message: types.Message, state: FSMContext):
    data = await state.get_data()
    await update_anime_code(data["code"], data["code"], message.text.strip())
    await message.answer("✅ Nomi yangilandi.", reply_markup=admin_keyboard())
    await state.finish()

# === Qism qo‘shish ===
@dp.message_handler(lambda m: m.text.startswith("➕"), state=EditAnimeStates.menu)
async def add_part_start(message: types.Message, state: FSMContext):
    await EditAnimeStates.waiting_for_new_part.set()
    await message.answer("🎞 Yangi qismni (video/document) yuboring:")

@dp.message_handler(content_types=["video","document"], state=EditAnimeStates.waiting_for_new_part)
async def add_part_finish(message: types.Message, state: FSMContext):
    data = await state.get_data()
    file_id = message.video.file_id if message.video else message.document.file_id
    await add_part_to_anime(data["code"], file_id)  # <== bu funksiyani database.py da yozish kerak
    await message.answer("✅ Qism qo‘shildi.", reply_markup=admin_keyboard())
    await state.finish()

# === Qismni o‘chirish ===
@dp.message_handler(lambda m: m.text.startswith("➖"), state=EditAnimeStates.menu)
async def delete_part_start(message: types.Message, state: FSMContext):
    await EditAnimeStates.waiting_for_part_delete.set()
    await message.answer("❌ O‘chirmoqchi bo‘lgan qism raqamini kiriting:")

@dp.message_handler(state=EditAnimeStates.waiting_for_part_delete)
async def delete_part_finish(message: types.Message, state: FSMContext):
    data = await state.get_data()
    part_number = int(message.text.strip())
    await delete_part_from_anime(data["code"], part_number)  # <== database.py ga qo‘shiladi
    await message.answer("✅ Qism o‘chirildi.", reply_markup=admin_keyboard())
    await state.finish()

# === Ortga ===
@dp.message_handler(lambda m: m.text.startswith("🔙"), state=EditAnimeStates.menu)
async def go_back(message: types.Message, state: FSMContext):
    await state.finish()
    await send_admin_panel(message)

# === ❌ Kodni o'chirish ===
@dp.message_handler(lambda m: m.text == "❌ Kodni o‘chirish")
async def ask_delete_code(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        return  # Faqat adminlar ruxsat etilgan
    await AdminStates.waiting_for_delete_code.set()
    await message.answer("🗑 Qaysi kodni o‘chirmoqchisiz? Kodni yuboring.", reply_markup=control_keyboard())

@dp.message_handler(state=AdminStates.waiting_for_delete_code)
async def delete_code_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        await state.finish()
        await send_admin_panel(message)
        return

    # Adminlikni qayta tekshirish (xavfsizlik uchun)
    if message.from_user.id not in ADMINS:
        await state.finish()
        return

    code = message.text.strip()
    if not code.isdigit():
        await message.answer("❗ Noto‘g‘ri format. Kod raqamini yuboring.", reply_markup=control_keyboard())
        return

    await state.finish()
    deleted = await delete_kino_code(code)
    if deleted:
        await message.answer(f"✅ Kod {code} o‘chirildi.", reply_markup=admin_keyboard())
    else:
        await message.answer("❌ Kod topilmadi yoki o‘chirib bo‘lmadi.", reply_markup=admin_keyboard())
        
# === ➕ Anime qo‘shish ===
@dp.message_handler(lambda m: m.text == "➕ Anime qo‘shish")
async def start_add_anime(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        return
    await message.answer("📝 Kodni kiriting (faqat raqam):", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_code.set()

# Universal "Boshqarish" tugmasi — barcha holatlarda bekor qiladi
@dp.message_handler(lambda m: m.text == "📡 Boshqarish", state="*")
async def cancel_via_control(message: types.Message, state: FSMContext):
    await state.finish()
    await send_admin_panel(message)

# Kodni qabul qilish — faqat raqam
@dp.message_handler(state=AddAnimeStates.waiting_for_code)
async def anime_code_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return  # cancel handler buni qayta ishlaydi

    if not message.text.isdigit():
        await message.answer("❗ Faqat raqam kiriting (masalan: 12345).", reply_markup=control_keyboard())
        return

    await state.update_data(code=message.text.strip())
    await message.answer("📝 Anime nomini kiriting:", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_title.set()

# Qolgan barcha handlerlar uchun ham shu logika — "Boshqarish"ni tekshirish + control_keyboard()
@dp.message_handler(state=AddAnimeStates.waiting_for_title)
async def anime_title_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return
    await state.update_data(title=message.text.strip())
    await message.answer("🎭 Janrini kiriting (masalan: Jangari, Sarguzasht, Fantastika):", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_genre.set()

@dp.message_handler(state=AddAnimeStates.waiting_for_genre)
async def anime_genre_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return
    await state.update_data(genre=message.text.strip())
    await message.answer("📺 Sezonni kiriting (masalan: 1, 2, 3):", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_season.set()

@dp.message_handler(state=AddAnimeStates.waiting_for_season)
async def anime_season_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return
    await state.update_data(season=message.text.strip())
    await message.answer("🎬 Sifatini kiriting (masalan: 720p, 1080p, 4K):", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_quality.set()

@dp.message_handler(state=AddAnimeStates.waiting_for_quality)
async def anime_quality_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return
    await state.update_data(quality=message.text.strip())
    await message.answer("📡 Kanal nomini kiriting:", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_channel_name.set()

@dp.message_handler(state=AddAnimeStates.waiting_for_channel_name)
async def anime_channel_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return
    await state.update_data(channel_name=message.text.strip())
    await message.answer("🎙 Ovoz berganini kiriting:", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_dubbed_by.set()

@dp.message_handler(state=AddAnimeStates.waiting_for_dubbed_by)
async def anime_dubbed_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return
    await state.update_data(dubbed_by=message.text.strip())
    await message.answer("🔢 Umumiy qismlar sonini kiriting:", reply_markup=control_keyboard())
    await AddAnimeStates.waiting_for_total_parts.set()

@dp.message_handler(state=AddAnimeStates.waiting_for_total_parts)
async def anime_total_parts_handler(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        return

    try:
        total_parts = int(message.text.strip())
        if total_parts <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❗ Faqat musbat butun son kiriting (masalan: 12).", reply_markup=control_keyboard())
        return

    await state.update_data(total_parts=total_parts)
    await message.answer(
        "📸 Reklama postini yuboring (rasm/video/file, caption bilan bo'lishi mumkin):",
        reply_markup=control_keyboard()
    )
    await AddAnimeStates.waiting_for_poster.set()

@dp.message_handler(content_types=["photo", "video", "document"], state=AddAnimeStates.waiting_for_poster)
async def anime_poster_handler(message: types.Message, state: FSMContext):
    # "Boshqarish" matni captionda bo'lishi ehtimoli past, lekin xavfsizlik uchun tekshirish shart emas
    # Chunki bu content_types handler — matn emas, media
    # Shu sababli faqat media tekshiriladi

    file_id = None
    poster_type = None

    if message.photo:
        file_id = message.photo[-1].file_id
        poster_type = "photo"
    elif message.video:
        file_id = message.video.file_id
        poster_type = "video"
    elif message.document:
        file_id = message.document.file_id
        poster_type = "document"
    else:
        await message.answer("❗ Faqat rasm, video yoki fayl yuboring.", reply_markup=control_keyboard())
        return

    caption = message.caption or ""
    await state.update_data(
        poster_file_id=file_id,
        poster_type=poster_type,
        caption=caption,
        parts_file_ids=[]
    )
    await message.answer(
        "📥 Endi qismlarni yuboring (video/file). Oxirida /done yuboring.",
        reply_markup=control_keyboard()
    )
    await AddAnimeStates.waiting_for_parts.set()

@dp.message_handler(content_types=["video", "document"], state=AddAnimeStates.waiting_for_parts)
async def anime_parts_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    parts = data.get("parts_file_ids", [])
    file_id = message.video.file_id if message.video else message.document.file_id
    parts.append(file_id)
    await state.update_data(parts_file_ids=parts)
    await message.answer(
        f"✅ Qism qo‘shildi. Hozircha {len(parts)} ta qism saqlandi.",
        reply_markup=control_keyboard()
    )

@dp.message_handler(commands=["done"], state=AddAnimeStates.waiting_for_parts)
async def anime_done_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    parts_file_ids = data.get("parts_file_ids", [])
    if not parts_file_ids:
        await message.answer("❗ Hech qanday qism yuborilmadi!", reply_markup=control_keyboard())
        return

    # Ma'lumotlarni olish
    code = data["code"]
    title = data["title"]
    poster_file_id = data["poster_file_id"]
    genre = data.get("genre", "")
    season = data.get("season", "1")
    quality = data.get("quality", "")
    channel_name = data.get("channel_name", "")
    dubbed_by = data.get("dubbed_by", "")
    total_parts = data.get("total_parts", len(parts_file_ids))

    caption = f"""{title}
──────────────────────
➤ Mavsum: {season}
➤ Qismlar: {total_parts}
➤ Sifati: {quality}
➤ Kanal: {channel_name}
➤ Janri: {genre}
➤ Ovoz berdi: {dubbed_by}
──────────────────────"""

    poster_type = data.get("poster_type", "photo")

    await add_anime(
        code, title, poster_file_id, parts_file_ids, caption,
        genre, season, quality, channel_name, dubbed_by, total_parts,
        poster_type=poster_type
    )

    await message.answer(
        f"✅ Anime saqlandi!\n\n"
        f"📌 Kod: <b>{code}</b>\n"
        f"📖 Nomi: <b>{title}</b>\n"
        f"🎭 Janr: {genre}\n"
        f"🎞 Qismlar soni: {total_parts}",  # ✅ faqat umumiy son
        reply_markup=admin_keyboard(),
        parse_mode="HTML"
    )
    await state.finish()

# === 📤 Post qilish (menyudan kirish) ===
@dp.message_handler(lambda m: m.text == "📤 Post qilish")
async def start_posting(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        return
    await PostStates.waiting_for_code.set()
    await message.answer("📌 Qaysi animeni post qilmoqchisiz? Kodni yuboring:", reply_markup=control_keyboard())

# === ➤ Post qilish (To'liq moslangan versiya) ===
@dp.message_handler(state=PostStates.waiting_for_code)
async def send_post_by_code(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        await state.finish()
        await send_admin_panel(message)
        return

    code = message.text.strip()
    if not code.isdigit():
        await message.answer("❌ Kod faqat raqamlardan iborat bo‘lishi kerak.", reply_markup=control_keyboard())
        return

    # ✅ Bazadan anime ma'lumotini olish
    kino = await get_kino_by_code(code)
    if not kino:
        await message.answer("❌ Bunday kod topilmadi.", reply_markup=control_keyboard())
        return

    # 🔘 Yuklab olish tugmasini yaratish
    download_btn = InlineKeyboardMarkup().add(
        InlineKeyboardButton(
            "✨Yuklab olish✨",
            url=f"https://t.me/{BOT_USERNAME}?start={code}"
        )
    )

    successful, failed = 0, 0
    for ch in MAIN_CHANNELS:
        try:
            file_id = kino['poster_file_id']
            caption = kino.get('caption', '')

            # Fayl turini aniqlash — `poster_type` mavjud bo'lsa undan foydalanamiz
            poster_type = kino.get('poster_type')

            if poster_type == "video":
                await bot.send_video(ch, file_id, caption=caption, reply_markup=download_btn)
            elif poster_type == "document":
                await bot.send_document(ch, file_id, caption=caption, reply_markup=download_btn)
            else:
                # Default: photo (Telegram ko'pincha rasm sifatida saqlaydi)
                await bot.send_photo(ch, file_id, caption=caption, reply_markup=download_btn)

            successful += 1
        except Exception as e:
            print(f"Xato kanal {ch} uchun: {e}")
            failed += 1

    await message.answer(
        f"✅ Post yuborildi.\n\n✅ Muvaffaqiyatli: {successful}\n❌ Xatolik: {failed}",
        reply_markup=admin_keyboard()
    )
    await state.finish()

# === Kodlar ro'yxati ===
@dp.message_handler(lambda m: m.text == "📄 Kodlar ro‘yxati")
async def show_all_animes(message: types.Message):
    kodlar = await get_all_codes()
    if not kodlar:
        await message.answer("Ba'zada hech qanday kodlar yo'q!")
        return
    kodlar = sorted(kodlar, key=lambda x: int(x["code"]))
    chunk_size = 100
    for i in range(0, len(kodlar), chunk_size):
        chunk = kodlar[i:i + chunk_size]
        text = "📄 *Barcha animelar:*\n\n"
        for row in chunk:
            text += f"`{row['code']}` – *{row['title']}*\n"
        await message.answer(text, parse_mode="Markdown")


# === Statistika ===
@dp.message_handler(lambda m: m.text == "📊 Statistika")
async def stats(message: types.Message):
    from database import db_pool
    async with db_pool.acquire() as conn:
        start = time.perf_counter()
        await conn.fetch("SELECT 1;")
        ping = (time.perf_counter() - start) * 1000
    kodlar = await get_all_codes()
    foydalanuvchilar = await get_user_count()
    today_users = await get_today_users()
    text = (
        f"💡 O'rtacha yuklanish: {ping:.2f} ms\n\n"
        f"👥 Foydalanuvchilar: {foydalanuvchilar} ta\n\n"
        f"📂 Barcha yuklangan animelar: {len(kodlar)} ta\n\n"
        f"📅 Bugun qo'shilgan foydalanuvchilar: {today_users} ta"
    )
    await message.answer(text, reply_markup=admin_keyboard())


# === Orqaga tugmasi ===
@dp.message_handler(lambda m: m.text == "⬅️ Orqaga", user_id=ADMINS)
async def back_to_admin_menu(message: types.Message):
    await send_admin_panel(message)

# === Habar yuborish ===
@dp.message_handler(lambda m: m.text == "📢 Habar yuborish", user_id=ADMINS)
async def ask_broadcast_info(message: types.Message):
    await AdminStates.waiting_for_broadcast_data.set()
    await message.answer(
        "📨 Habar yuborish uchun format:\n`@kanal xabar_id`",
        parse_mode="Markdown",
        reply_markup=control_keyboard()
    )


@dp.message_handler(state=AdminStates.waiting_for_broadcast_data)
async def send_forward_only(message: types.Message, state: FSMContext):
    if message.text == "📡 Boshqarish":
        await state.finish()
        await send_admin_panel(message)
        return

    parts = message.text.strip().split()
    if len(parts) != 2:
        await message.answer("❗ Format noto‘g‘ri. Masalan: `@kanalim 123`", reply_markup=control_keyboard())
        return

    channel_username, msg_id = parts
    if not msg_id.isdigit():
        await message.answer("❗ Xabar ID raqam bo‘lishi kerak.", reply_markup=control_keyboard())
        return

    msg_id = int(msg_id)
    users = await get_all_user_ids()
    success = 0
    fail = 0

    for index, user_id in enumerate(users, start=1):
        try:
            await bot.forward_message(user_id, channel_username, msg_id)
            success += 1
        except Exception as e:
            print(f"Xatolik {user_id} uchun: {e}")
            fail += 1

        # Har 20 ta yuborilganda 1 sekund kutish
        if index % 20 == 0:
            await asyncio.sleep(1.5)

    # Shu yerda state tugatiladi
    await state.finish()

    await message.answer(
        f"✅ Yuborildi: {success} ta\n❌ Xatolik: {fail} ta",
        reply_markup=admin_keyboard()
    )

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import asyncio

# === Kodni qidirish (raqam) ===
@dp.message_handler(lambda message: message.text.isdigit())
async def handle_code_message(message: types.Message):
    global BOT_ACTIVE
    if not BOT_ACTIVE and message.from_user.id not in ADMINS:
        await message.answer("📴 Bot hozircha o'chirilgan.")
        return

    # Qolgan qism — obuna, stat, post yuborish...
    unsubscribed = await get_unsubscribed_channels(message.from_user.id)
    if unsubscribed:
        markup = await make_unsubscribed_markup(message.from_user.id, message.text)
        await message.answer(
            "❗ Anime olishdan oldin quyidagi kanal(lar)ga obuna bo‘ling:",
            reply_markup=markup
        )
        return

    code = message.text
    await increment_stat(code, "init")
    await increment_stat(code, "searched")
    await send_reklama_post(message.from_user.id, code)
    await increment_stat(code, "viewed")

# === Reklama post yuborish ===
async def send_reklama_post(user_id, code):
    data = await get_kino_by_code(code)
    if not data:
        await bot.send_message(user_id, "❌ Kod topilmadi.")
        return

    # Ma'lumotlarni olish
    title = data.get("title", "Noma'lum")
    season = data.get("season", "1")
    total_parts = data.get("total_parts", "?")
    quality = data.get("quality", "")
    channel_name = data.get("channel_name", "")
    genre = data.get("genre", "")
    dubbed_by = data.get("dubbed_by", "")
    poster_file_id = data.get("poster_file_id")
    poster_type = data.get("poster_type", "photo")

    # ✅ Dinamik caption — har doim yangi
    caption = f"""{title}
──────────────────────
➤ Mavsum: {season}
➤ Qismlar: {total_parts}
➤ Sifati: {quality}
➤ Kanal: {channel_name}
➤ Janri: {genre}
➤ Ovoz berdi: {dubbed_by}
──────────────────────"""

    keyboard = InlineKeyboardMarkup().add(
        InlineKeyboardButton("✨Tomosha qilish✨", callback_data=f"download:{code}")
    )

    try:
        if not poster_file_id:
            await bot.send_message(user_id, caption, reply_markup=keyboard)
        elif poster_type == "video":
            await bot.send_video(user_id, poster_file_id, caption=caption, reply_markup=keyboard)
        elif poster_type == "document":
            await bot.send_document(user_id, poster_file_id, caption=caption, reply_markup=keyboard)
        else:  # photo
            await bot.send_photo(user_id, poster_file_id, caption=caption, reply_markup=keyboard)
    except Exception as e:
        print(f"Reklama post yuborishda xatolik: {e}")
        await bot.send_message(user_id, "❌ Reklama postni yuborib bo‘lmadi.")


# === Yuklab olish tugmasi bosilganda ===
@dp.callback_query_handler(lambda c: c.data.startswith("download:"))
async def download_all(callback: types.CallbackQuery):
    code = callback.data.split(":")[1]
    result = await get_kino_by_code(code)
    if not result:
        await callback.message.answer("❌ Kod topilmadi.")
        return

    title = result.get("title", "Anime")
    parts_file_ids = result.get("parts_file_ids", [])
    if not parts_file_ids:
        await callback.message.answer("❌ Hech qanday qism topilmadi.")
        return

    await callback.answer("⏳ Yuklanmoqda, biroz kuting...")

    for idx, file_id in enumerate(parts_file_ids, start=1):
        try:
            caption = f"{title} [{idx}-qism]"
            await bot.send_document(
                chat_id=callback.from_user.id,
                document=file_id,
                caption=caption
            )
            await asyncio.sleep(0.1)  # flood control
        except Exception as e:
            print(f"Xatolik yuborishda {file_id}: {e}")
# === START ===
async def on_startup(dp):
    global ADMINS
    await init_db()
    db_admins = await get_all_admins()
    ADMINS.update(db_admins)
    print("✅ PostgreSQL bazaga ulandi!")

if __name__ == "__main__":
    executor.start_polling(dp, skip_updates=False, on_startup=on_startup)
