"""Small Telegram UI compatibility helpers."""

from telegram.error import BadRequest


async def edit_callback_message_text_aware_of_animation(
    callback_query,
    text,
    original_edit_message_text,
    *args,
    **kwargs,
):
    """Edit callback messages, ignoring only Telegram's unchanged-message error."""
    message = getattr(callback_query, "message", None)
    result_message = message
    try:
        if message is not None and getattr(message, "animation", None) is not None:
            if len(str(text)) > 1024:
                result_message = await message.reply_text(text, *args, **kwargs)
                await callback_query.edit_message_reply_markup(reply_markup=None)
                return result_message
            return await callback_query.edit_message_caption(
                caption=text,
                *args,
                **kwargs,
            )
        return await original_edit_message_text(
            callback_query,
            text,
            *args,
            **kwargs,
        )
    except BadRequest as exc:
        if "message is not modified" in str(exc).casefold():
            return result_message
        raise
