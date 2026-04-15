import nest_asyncio
nest_asyncio.apply()

import asyncio
import signal
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler, ConversationHandler
import config
import database as db
import handlers

async def main():
    await db.init_db()

    app = (
        Application.builder()
        .token(config.TELEGRAM_TOKEN)
        .connect_timeout(60.0)
        .read_timeout(60.0)
        .write_timeout(60.0)
        .concurrent_updates(True)
        .build()
    )

    app.add_handler(CommandHandler("start", handlers.start))
    app.add_handler(CommandHandler("me", handlers.me))
    app.add_handler(CommandHandler("profile", handlers.profile))
    app.add_handler(CommandHandler("find", handlers.find))
    app.add_handler(CommandHandler("status", handlers.status))
    app.add_handler(CommandHandler("delete", handlers.delete_profile))
    app.add_handler(CallbackQueryHandler(handlers.delete_callback, pattern="^del_"))
    app.add_handler(MessageHandler(filters.Regex(r'^DELETE$'), handlers.delete_text))

    reg_conv = ConversationHandler(
        entry_points=[CommandHandler("register", handlers.register_start)],
        states={
            config.REG_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.register_name)],
            config.REG_LANES: [CallbackQueryHandler(handlers.register_lanes, pattern="^lane_|^lane_done")],
            config.REG_HEROES: [MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.register_heroes)],
            config.REG_CONFIRM: [CallbackQueryHandler(handlers.register_confirm, pattern="^reg_confirm_")],
        },
        fallbacks=[CommandHandler("cancel", handlers.cancel)]
    )
    app.add_handler(reg_conv)

    upd_conv = ConversationHandler(
        entry_points=[CommandHandler("update", handlers.update_start)],
        states={
            config.UPD_MULTI: [
                CallbackQueryHandler(handlers.update_callback, pattern="^upd_name|^upd_heroes|^upd_lanes"),
                CallbackQueryHandler(handlers.update_lanes, pattern="^lane_|^lane_done"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.update_text_name),
            ],
            config.UPD_HEROES_TEXT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.update_text_heroes),
            ],
        },
        fallbacks=[CommandHandler("cancel", handlers.cancel)]
    )
    app.add_handler(upd_conv)

    print("🚀 Бот запущен и готов к работе!")
    
    # Запускаем polling и вручную управляем остановкой
    stop_event = asyncio.Event()
    
    def signal_handler():
        print("\nОстанавливаю бота...")
        stop_event.set()
    
    loop = asyncio.get_event_loop()
    loop.add_signal_handler(signal.SIGINT, signal_handler)
    loop.add_signal_handler(signal.SIGTERM, signal_handler)
    
    try:
        async with app:
            await app.updater.start_polling()
            await stop_event.wait()
    finally:
        await app.updater.stop()
        await app.shutdown()
        print("Бот остановлен.")

if __name__ == "__main__":
    asyncio.run(main())
