from telegram import InlineKeyboardButton, InlineKeyboardMarkup
import config

def build_lanes_keyboard(selected):
    kb = [
        [InlineKeyboardButton(
            f"✅ {lane}" if lane in selected else lane,
            callback_data=f"lane_{lane}"
        )]
        for lane in config.LANES
    ]
    kb.append([InlineKeyboardButton("✅ Готово", callback_data="lane_done")])
    return InlineKeyboardMarkup(kb)
