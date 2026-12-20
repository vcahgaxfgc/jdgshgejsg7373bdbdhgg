"""Small, testable helpers for channel moderation and protection."""

from collections import deque
from datetime import datetime
import os
import unicodedata
from zoneinfo import ZoneInfo


CHANNEL_PURGE_THRESHOLD = 3
CHANNEL_PURGE_WINDOW_SECONDS = 20
CHANNEL_PURGE_BURST_THRESHOLD = 2
CHANNEL_PURGE_BURST_WINDOW_SECONDS = 5
SAUDI_TIMEZONE = ZoneInfo("Asia/Riyadh")

_ARABIC_WEEKDAYS = (
    "الاثنين",
    "الثلاثاء",
    "الأربعاء",
    "الخميس",
    "الجمعة",
    "السبت",
    "الأحد",
)
_ARABIC_MONTHS = (
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)
_ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def parse_moderation_command(text):
    """Parse the requested Arabic moderation command and optional target."""
    normalized_text = " ".join(str(text or "").strip().split())
    normalized_command = normalized_text.casefold()
    if normalized_command in (
        "استثناء المالك من الحماية",
        "اعفاء المالك من الحماية",
        "إعفاء المالك من الحماية",
        "حماية المالك",
    ):
        return "owner_exemption", None

    parts = normalized_text.split()
    if not parts:
        return None

    command = parts[0].lstrip("/")
    command = command.split("@", 1)[0].casefold()
    rest = parts[1:]

    action = None
    if command in ("رفع", "ارفع"):
        action = "promote"
        if rest and rest[0].casefold() in ("مشرف", "مشرفين"):
            rest = rest[1:]
        elif rest and not (
            rest[0].startswith("@") or rest[0].isdecimal()
        ):
            return None
    elif command in ("تنزيل", "نزل"):
        action = "demote"
        if rest and rest[0].casefold() in ("مشرف", "مشرفين"):
            rest = rest[1:]
    elif command in ("حظر", "احظر", "إحظر"):
        action = "ban"
    elif command in ("فك", "الغاء", "إلغاء"):
        if command == "فك" and rest and rest[0].casefold() not in (
            "حظر",
            "الحظر",
        ):
            if rest[0].startswith("@") or rest[0].isdecimal():
                action = "unban"
            else:
                return None
        else:
            action = "unban"
            if rest and rest[0].casefold() in ("حظر", "الحظر"):
                rest = rest[1:]
    else:
        return None

    target = rest[0] if rest else None
    if target and not (
        target.startswith("@") or target.isdecimal()
    ):
        return None
    if len(rest) > 1:
        return None
    return action, target


def normalize_signature(value):
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = "".join(
        character
        for character in text
        if character != "ـ" and unicodedata.category(character) != "Mn"
    )
    return " ".join(text.casefold().split())


def admin_for_signature(signature, administrators):
    """Resolve a channel signature only when it uniquely matches an admin."""
    signature = normalize_signature(signature)
    if not signature:
        return None

    matches = {}
    for member in administrators or ():
        user = getattr(member, "user", None) or member
        user_id = getattr(user, "id", None)
        if not user_id:
            continue
        first_name = str(getattr(user, "first_name", "") or "").strip()
        last_name = str(getattr(user, "last_name", "") or "").strip()
        aliases = {
            normalize_signature(first_name),
            normalize_signature(f"{first_name} {last_name}"),
        }
        aliases.discard("")
        if signature in aliases:
            matches[int(user_id)] = user
    return next(iter(matches.values())) if len(matches) == 1 else None


def format_saudi_datetime(now=None):
    """Format a 12-hour Arabic date/time in the Asia/Riyadh timezone."""
    current = now or datetime.now(SAUDI_TIMEZONE)
    if current.tzinfo is None:
        current = current.replace(tzinfo=SAUDI_TIMEZONE)
    else:
        current = current.astimezone(SAUDI_TIMEZONE)

    hour = current.hour % 12 or 12
    period = "صباحًا" if current.hour < 12 else "مساءً"
    time_text = f"{hour:02d}:{current.minute:02d} {period}"
    date_text = (
        f"{_ARABIC_WEEKDAYS[current.weekday()]}، "
        f"{current.day} {_ARABIC_MONTHS[current.month - 1]} {current.year}"
    )
    return f"{time_text.translate(_ARABIC_DIGITS)} — {date_text.translate(_ARABIC_DIGITS)} — توقيت الرياض"


CHANNEL_PERMISSION_LABELS = {
    "manage_chat": "إدارة القناة",
    "change_info": "تغيير معلومات القناة",
    "post_messages": "نشر الرسائل",
    "edit_messages": "تعديل الرسائل",
    "delete_messages": "حذف الرسائل",
    "invite_users": "دعوة المستخدمين",
    "restrict_members": "حظر الأعضاء",
    "pin_messages": "تثبيت الرسائل",
    "promote_members": "إضافة مشرفين",
    "manage_video_chats": "إدارة مكالمات الفيديو",
    "post_stories": "نشر القصص",
    "edit_stories": "تعديل القصص",
    "delete_stories": "حذف القصص",
    "manage_direct_messages": "إدارة الرسائل المباشرة",
    "manage_tags": "إدارة العلامات",
}


def bot_api_from(context_or_bot):
    """Return a Bot API client from either a Telegram bot or callback context."""
    required_methods = ("get_chat", "get_chat_member")
    if all(callable(getattr(context_or_bot, name, None)) for name in required_methods):
        return context_or_bot

    bot = getattr(context_or_bot, "bot", None)
    if all(callable(getattr(bot, name, None)) for name in required_methods):
        return bot

    raise TypeError("expected a Telegram Bot or a context containing one")


def channel_photo_backup_path(directory, channel_id):
    return os.path.join(os.fspath(directory), f"{int(channel_id)}.jpg")


def write_channel_photo_backup(directory, channel_id, photo_bytes):
    """Atomically save one private, durable photo snapshot per channel."""
    content = bytes(photo_bytes)
    if not content:
        raise ValueError("channel photo backup cannot be empty")

    os.makedirs(directory, mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    path = channel_photo_backup_path(directory, channel_id)
    temporary_path = f"{path}.tmp"
    try:
        with open(temporary_path, "wb") as backup_file:
            backup_file.write(content)
            backup_file.flush()
            os.fsync(backup_file.fileno())
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, path)
    except Exception:
        try:
            os.remove(temporary_path)
        except FileNotFoundError:
            pass
        raise
    return path


def read_channel_photo_backup(directory, channel_id):
    path = channel_photo_backup_path(directory, channel_id)
    try:
        with open(path, "rb") as backup_file:
            content = backup_file.read()
    except FileNotFoundError:
        return None
    return content or None


def downloaded_photo_bytes(downloaded):
    """Normalize an in-memory photo download to non-empty bytes."""
    if isinstance(downloaded, (bytes, bytearray, memoryview)):
        content = bytes(downloaded)
    else:
        getvalue = getattr(downloaded, "getvalue", None)
        if not callable(getvalue):
            raise TypeError("photo download must be bytes or an in-memory file")
        content = bytes(getvalue())
    if not content:
        raise ValueError("photo download is empty")
    return content


def delete_channel_photo_backup(directory, channel_id):
    path = channel_photo_backup_path(directory, channel_id)
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def channel_backup_due(last_backup_at, now, interval_seconds=3600):
    try:
        last_backup_at = float(last_backup_at)
        now = float(now)
    except (TypeError, ValueError):
        return True
    return (
        last_backup_at <= 0
        or now < last_backup_at
        or now - last_backup_at >= interval_seconds
    )


def permission_values(member, permission_labels):
    """Return permissions from Bot API or Pyrogram member-like objects."""
    values = {}
    privileges = getattr(member, "privileges", None)
    for key in permission_labels:
        field = f"can_{key}"
        value = getattr(member, field, None)
        if value is None and privileges is not None:
            if isinstance(privileges, dict):
                value = privileges.get(field)
            else:
                value = getattr(privileges, field, False)
        values[key] = bool(value)
    return values


def api_permission_values(permissions, grantable=None):
    """Build keyword arguments accepted by promoteChatMember."""
    grantable = grantable or {}
    return {
        f"can_{key}": bool(value) and bool(grantable.get(key, True))
        for key, value in permissions.items()
    }


def record_removal(
    events,
    timestamp,
    target_id,
    window_seconds=CHANNEL_PURGE_WINDOW_SECONDS,
):
    """Track unique removed users within the rolling time window."""
    if not isinstance(events, deque):
        raise TypeError("events must be a collections.deque")
    while events and timestamp - events[0][0] > window_seconds:
        events.popleft()
    target_id = int(target_id)
    if not any(existing_id == target_id for _, existing_id in events):
        events.append((timestamp, target_id))
    return len({existing_id for _, existing_id in events})


def detect_channel_purge(events, timestamp):
    """Return affected IDs and the threshold/window that detected a purge."""
    if not isinstance(events, deque):
        raise TypeError("events must be a collections.deque")

    all_targets = []
    burst_targets = []
    for event_time, target_id in events:
        age = float(timestamp) - float(event_time)
        target_id = int(target_id)
        if age < 0 or age > CHANNEL_PURGE_WINDOW_SECONDS:
            continue
        if target_id not in all_targets:
            all_targets.append(target_id)
        if age <= CHANNEL_PURGE_BURST_WINDOW_SECONDS and target_id not in burst_targets:
            burst_targets.append(target_id)

    if len(all_targets) >= CHANNEL_PURGE_THRESHOLD:
        return all_targets, CHANNEL_PURGE_THRESHOLD, CHANNEL_PURGE_WINDOW_SECONDS
    if len(burst_targets) >= CHANNEL_PURGE_BURST_THRESHOLD:
        return (
            burst_targets,
            CHANNEL_PURGE_BURST_THRESHOLD,
            CHANNEL_PURGE_BURST_WINDOW_SECONDS,
        )
    return [], 0, 0


def event_action_name(event):
    action = getattr(event, "action", "")
    return str(getattr(action, "value", action)).lower()


def event_actor_id(event):
    user = getattr(event, "user", None)
    return getattr(user, "id", None)


def promoted_user(event):
    member = getattr(event, "new_administrator_privileges", None)
    return getattr(getattr(member, "user", None), "id", None)
