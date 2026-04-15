from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler
import config
import database as db
import keyboards as kb

# ---------- Базовые команды ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Привет! Я бот для MLBB.\n\n"
        "/register — создать профиль\n"
        "/me — свой профиль\n"
        "/profile <ник> — чужой профиль\n"
        "/update — изменить данные\n"
        "/delete — удалить профиль\n"
        "/find <роль> — найти игроков\n"
        "/status — скрыть/показать профиль"
    )

async def me(update: Update, context: ContextTypes.DEFAULT_TYPE):
    player = await db.get_player_by_tid(update.effective_user.id)
    if not player:
        await update.message.reply_text("❌ У вас нет профиля. /register")
        return
    text = await db.format_profile(player)
    await update.message.reply_text(text)

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("⚠️ Укажите ник: /profile Имя")
        return
    name = " ".join(context.args)
    player = await db.get_player_by_name(name)
    if not player:
        await update.message.reply_text(f"❌ Профиль '{name}' не найден.")
        return
    text = await db.format_profile(player)
    await update.message.reply_text(text)

async def find(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("⚠️ Укажите роль: /find Gold Lane")
        return
    role = " ".join(context.args)
    if role.lower() not in config.LANES_SET:
        await update.message.reply_text(f"❌ Неизвестная роль. Доступные: {', '.join(config.LANES)}")
        return
    players = await db.find_players_by_role(role)
    if not players:
        await update.message.reply_text(f"🔍 Нет игроков с ролью {role}")
        return
    lines = [f"👤 {p['display_name']} | ELO: {p['elo']} | ID: {p['player_id']}" for p in players]
    await update.message.reply_text(f"🎯 Игроки ({role}):\n" + "\n".join(lines))

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tid = update.effective_user.id
    player = await db.get_player_by_tid(tid)
    if not player:
        await update.message.reply_text("❌ У вас нет профиля.")
        return
    new_visible = not player['visible']
    await db.update_player_visibility(tid, new_visible)
    state = "видим" if new_visible else "скрыт"
    await update.message.reply_text(f"✅ Ваш профиль теперь {state} в поиске.")

async def delete_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tid = update.effective_user.id
    player = await db.get_player_by_tid(tid)
    if not player:
        await update.message.reply_text("❌ У вас нет профиля.")
        return
    keyboard = [
        [InlineKeyboardButton("✅ Да, удалить", callback_data=f"del_confirm_{player['player_id']}")],
        [InlineKeyboardButton("❌ Отмена", callback_data="del_cancel")]
    ]
    await update.message.reply_text(
        "⚠️ Вы уверены, что хотите удалить профиль?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def delete_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    tid = query.from_user.id
    if data == "del_cancel":
        await query.edit_message_text("❌ Удаление отменено.")
        return
    if data.startswith("del_confirm_"):
        pid = int(data.split("_")[-1])
        player = await db.get_player_by_tid(tid)
        if not player or player['player_id'] != pid:
            await query.edit_message_text("❌ Нет прав.")
            return
        context.user_data["delete_pid"] = pid
        await query.edit_message_text("🔐 Для подтверждения введите слово DELETE")
        return

async def delete_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text.strip().upper() != "DELETE":
        await update.message.reply_text("❌ Неверно. Удаление отменено.")
        context.user_data.clear()
        return
    pid = context.user_data.get("delete_pid")
    tid = update.effective_user.id
    player = await db.get_player_by_tid(tid)
    if not pid or not player or player['player_id'] != pid:
        await update.message.reply_text("❌ Ошибка прав.")
        context.user_data.clear()
        return
    await db.delete_player(tid)
    await update.message.reply_text("✅ Профиль удалён.")
    context.user_data.clear()

# ---------- Регистрация ----------
async def lanes_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, state):
    query = update.callback_query
    await query.answer()
    data = query.data
    selected = context.user_data["selected_lanes"]
    if data == "lane_done":
        if not selected:
            await query.answer("Выберите хотя бы одну линию!", show_alert=True)
            return state
        if context.user_data.get("in_update"):
            tid = query.from_user.id
            player = await db.get_player_by_tid(tid)
            if player:
                await db.update_player_lanes(tid, selected)
            await query.edit_message_text("✅ Линии обновлены.")
            context.user_data.clear()
            return ConversationHandler.END
        else:
            await query.edit_message_text(
                "❤️ Введите ваших любимых героев через запятую (например: Ланселот, Алукард, Мия):"
            )
            return config.REG_HEROES
    value = data[5:]
    if value in selected:
        selected.remove(value)
    else:
        selected.append(value)
    await query.edit_message_text(
        f"Выбрано линий: {', '.join(selected) or 'нет'}",
        reply_markup=kb.build_lanes_keyboard(selected)
    )
    return state

async def register_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await db.get_player_by_tid(update.effective_user.id):
        await update.message.reply_text("❌ У вас уже есть профиль. /update")
        return ConversationHandler.END
    await update.message.reply_text("Введите ваш никнейм:")
    return config.REG_NAME

async def register_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if not name or len(name) > 30:
        await update.message.reply_text("⚠️ Имя от 1 до 30 символов. Попробуйте снова:")
        return config.REG_NAME
    if await db.is_name_taken(name):
        await update.message.reply_text("❌ Имя занято. Выберите другое:")
        return config.REG_NAME
    context.user_data["reg_name"] = name
    context.user_data["selected_lanes"] = []
    context.user_data["in_update"] = False
    await update.message.reply_text(
        "🎯 Выберите игровые линии (можно несколько):",
        reply_markup=kb.build_lanes_keyboard([])
    )
    return config.REG_LANES

async def register_lanes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await lanes_callback_handler(update, context, config.REG_LANES)

async def register_heroes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    heroes_raw = update.message.text.strip()
    heroes = [h.strip() for h in heroes_raw.split(",") if h.strip()]
    if not heroes:
        await update.message.reply_text("⚠️ Нужно указать хотя бы одного героя. Попробуйте снова:")
        return config.REG_HEROES
    context.user_data["selected_heroes"] = heroes
    name = context.user_data["reg_name"]
    lanes = ", ".join(context.user_data["selected_lanes"])
    heroes_str = ", ".join(heroes)
    text = f"📋 Подтвердите:\n👤 {name}\n🎯 {lanes}\n❤️ {heroes_str}"
    kb_confirm = [
        [InlineKeyboardButton("✅ Создать", callback_data="reg_confirm_yes")],
        [InlineKeyboardButton("✏️ Изменить", callback_data="reg_confirm_no")]
    ]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb_confirm))
    return config.REG_CONFIRM

async def register_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "reg_confirm_no":
        await query.edit_message_text("❌ Регистрация отменена. /register")
        context.user_data.clear()
        return ConversationHandler.END
    tid = query.from_user.id
    name = context.user_data["reg_name"]
    heroes = context.user_data["selected_heroes"]
    lanes = context.user_data["selected_lanes"]
    await db.save_player_data(tid, name, heroes, lanes)
    player = await db.get_player_by_tid(tid)
    text = await db.format_profile(player)
    await query.edit_message_text(f"✅ Регистрация завершена!\n\n{text}")
    context.user_data.clear()
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Действие отменено.")
    context.user_data.clear()
    return ConversationHandler.END

# ---------- Обновление ----------
async def update_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await db.get_player_by_tid(update.effective_user.id):
        await update.message.reply_text("❌ Нет профиля.")
        return ConversationHandler.END
    keyboard = [
        [InlineKeyboardButton("👤 Никнейм", callback_data="upd_name")],
        [InlineKeyboardButton("❤️ Герои", callback_data="upd_heroes")],
        [InlineKeyboardButton("🎯 Роли", callback_data="upd_lanes")]
    ]
    await update.message.reply_text("Что изменить?", reply_markup=InlineKeyboardMarkup(keyboard))
    return config.UPD_MULTI

async def update_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    tid = query.from_user.id
    player = await db.get_player_by_tid(tid)
    if not player:
        await query.edit_message_text("❌ Профиль не найден.")
        return ConversationHandler.END
    if data == "upd_name":
        await query.edit_message_text("Введите новый никнейм:")
        context.user_data["upd_field"] = "name"
        return config.UPD_MULTI
    elif data == "upd_heroes":
        await query.edit_message_text("❤️ Введите новый список героев через запятую:")
        context.user_data["upd_field"] = "heroes"
        return config.UPD_HEROES_TEXT
    elif data == "upd_lanes":
        context.user_data["selected_lanes"] = player['lanes'].copy()
        context.user_data["upd_field"] = "lanes"
        context.user_data["in_update"] = True
        await query.edit_message_text(
            "Выберите линии:",
            reply_markup=kb.build_lanes_keyboard(player['lanes'])
        )
        return config.UPD_MULTI

async def update_text_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("upd_field") != "name":
        return
    name = update.message.text.strip()
    tid = update.effective_user.id
    if not name or len(name) > 30:
        await update.message.reply_text("⚠️ Некорректно. Попробуйте снова:")
        return config.UPD_MULTI
    if await db.is_name_taken(name, exclude_tid=tid):
        await update.message.reply_text("❌ Имя занято. Введите другое:")
        return config.UPD_MULTI
    await db.update_player_display_name(tid, name)
    await update.message.reply_text("✅ Имя обновлено.")
    context.user_data.clear()
    return ConversationHandler.END

async def update_text_heroes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("upd_field") != "heroes":
        return
    heroes_raw = update.message.text.strip()
    heroes = [h.strip() for h in heroes_raw.split(",") if h.strip()]
    if not heroes:
        await update.message.reply_text("⚠️ Нужно указать хотя бы одного героя. Попробуйте снова:")
        return config.UPD_HEROES_TEXT
    await db.update_player_heroes(update.effective_user.id, heroes)
    await update.message.reply_text("✅ Герои обновлены.")
    context.user_data.clear()
    return ConversationHandler.END

async def update_lanes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await lanes_callback_handler(update, context, config.UPD_MULTI)
