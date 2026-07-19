import os
import re
from datetime import datetime

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters
)

from database import *
from config import *

# ============================================================
# UTILITY FUNCTIONS
# ============================================================

async def check_force_join(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check if user has joined all required channels."""
    channels = get_channels()
    if not channels:
        return True

    user_id = update.effective_user.id
    user = update.effective_user

    for ch in channels:
        try:
            member = await context.bot.get_chat_member(chat_id=ch["channel_id"], user_id=user_id)
            if member.status in ["left", "kicked"]:
                return False
        except Exception:
            return False
    return True


async def force_join_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send force join message to user."""
    channels = get_channels()
    text = "⚠️ *You must join the following channels to use this bot:*\n\n"
    keyboard = []

    for ch in channels:
        text += f"📢 {ch['title'] or ch['channel_username'] or ch['channel_id']}\n"
        if ch["channel_username"]:
            keyboard.append([InlineKeyboardButton(
                f"📢 Join {ch['title'] or ch['channel_username']}",
                url=f"https://t.me/{ch['channel_username'].lstrip('@')}"
            )])

    keyboard.append([InlineKeyboardButton("✅ I Joined", callback_data="check_join")])

    if update.message:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    elif update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


def get_main_keyboard(user_id):
    """Get main menu keyboard for a user."""
    keyboard = [
        [InlineKeyboardButton("☁️ My Cloud Storage", callback_data=CALLBACK_USER_STORAGE)],
        [InlineKeyboardButton("👤 My Profile", callback_data=CALLBACK_MY_PROFILE)],
    ]
    if is_admin(user_id):
        keyboard.append([InlineKeyboardButton("⚙️ Admin Panel", callback_data=CALLBACK_ADMIN_PANEL)])
    return InlineKeyboardMarkup(keyboard)


# ============================================================
# START & REGISTRATION HANDLERS
# ============================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    user = update.effective_user
    user_id = user.id

    config = load_config()

    # First-time setup: first user becomes owner
    if config["owner_id"] is None:
        config["owner_id"] = user_id
        config["setup_complete"] = True
        config["admin_password"] = "admin123"
        save_config(config)

        # Add owner as admin
        add_admin(user_id, user_id)

        await update.message.reply_text(
            "🚀 *Bot Setup Complete!*\n\n"
            f"You are the **Owner** (ID: `{user_id}`)\n"
            "Default admin password: `admin123`\n"
            "Use the Admin Panel button (after registering) to manage the bot.\n\n"
            "⚠️ *Change the password immediately from the Admin Panel!*",
            parse_mode="Markdown"
        )

    # Check if banned
    if is_banned(user_id):
        await update.message.reply_text("❌ You are banned from using this bot.")
        return ConversationHandler.END

    # Check if already registered
    if user_exists(user_id):
        # Check force join
        joined = await check_force_join(update, context)
        if not joined:
            await force_join_message(update, context)
            return ConversationHandler.END
        await show_main_menu(update, context)
        return ConversationHandler.END

    # Check force join before registration
    joined = await check_force_join(update, context)
    if not joined:
        await force_join_message(update, context)
        return ConversationHandler.END

    # Ask for phone number
    contact_keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton("📱 Share My Phone Number", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

    await update.message.reply_text(
        "👋 *Welcome to Cloud Storage Bot!*\n\n"
        "To register, please share your phone number.\n"
        "Your number will be kept private and secure.",
        reply_markup=contact_keyboard,
        parse_mode="Markdown"
    )

    return STATE_WAITING_PHONE


async def receive_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive phone number from user."""
    contact = update.message.contact
    user = update.effective_user

    if contact.user_id != user.id:
        await update.message.reply_text("❌ Please share **your own** phone number.", parse_mode="Markdown")
        return STATE_WAITING_PHONE

    phone = contact.phone_number

    # Register user
    register_user(
        user_id=user.id,
        phone=phone,
        username=user.username or "",
        first_name=user.first_name or "",
        last_name=user.last_name or ""
    )

    await update.message.reply_text(
        "✅ *Registration Successful!*\n\n"
        "Welcome to Cloud Storage Bot.",
        reply_markup=ReplyKeyboardMarkup.remove_keyboard(),
        parse_mode="Markdown"
    )

    await show_main_menu(update, context)
    return ConversationHandler.END


async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show the main menu."""
    user_id = update.effective_user.id
    user = get_user(user_id)

    if not user:
        if update.message:
            await update.message.reply_text("Please use /start to register first.")
        elif update.callback_query:
            await update.callback_query.edit_message_text("Please use /start to register first.")
        return

    storage_used = format_bytes(user["storage_used_bytes"])
    storage_limit = format_bytes(user["storage_limit_bytes"])

    text = (
        f"🏠 *Main Menu*\n\n"
        f"📊 Storage: {storage_used} / {storage_limit}\n"
        f"👤 User: {user['first_name'] or user['username'] or user_id}"
    )

    if update.message:
        await update.message.reply_text(text, reply_markup=get_main_keyboard(user_id), parse_mode="Markdown")
    elif update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=get_main_keyboard(user_id), parse_mode="Markdown")


# ============================================================
# PROFILE HANDLER
# ============================================================

async def my_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user profile."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    user = get_user(user_id)

    if not user:
        await query.edit_message_text("❌ User not found. Use /start to register.")
        return

    storage_used = format_bytes(user["storage_used_bytes"])
    storage_limit = format_bytes(user["storage_limit_bytes"])

    plan_name = "Free"
    plan = get_plan(user["plan_id"]) if user["plan_id"] else None
    if plan:
        plan_name = plan["name"]

    expiry = user["plan_expiry"] or "N/A"

    text = (
        f"👤 *Your Profile*\n\n"
        f"🆔 ID: `{user_id}`\n"
        f"📱 Phone: `{user['phone'] or 'N/A'}`\n"
        f"👤 Username: @{user['username'] or 'N/A'}\n"
        f"📛 Name: {user['first_name'] or ''} {user['last_name'] or ''}\n"
        f"📅 Joined: {user['joined_date']}\n\n"
        f"💾 *Storage:* {storage_used} / {storage_limit}\n"
        f"📋 Plan: {plan_name}\n"
        f"⏳ Plan Expiry: {expiry}\n"
    )

    keyboard = [[InlineKeyboardButton("🔙 Back to Main Menu", callback_data=CALLBACK_BACK_MAIN)]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# ============================================================
# CLOUD STORAGE HANDLERS
# ============================================================

async def cloud_storage_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show cloud storage main menu."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id

    if is_banned(user_id):
        await query.edit_message_text("❌ You are banned from using this bot.")
        return

    user = get_user(user_id)
    storage_used = format_bytes(user["storage_used_bytes"])
    storage_limit = format_bytes(user["storage_limit_bytes"])
    usage_pct = (user["storage_used_bytes"] / user["storage_limit_bytes"] * 100) if user["storage_limit_bytes"] > 0 else 0

    folders = get_user_folders(user_id)
    files = get_user_files(user_id)

    text = (
        f"☁️ *Cloud Storage*\n\n"
        f"💾 Used: {storage_used} / {storage_limit} ({usage_pct:.1f}%)\n"
        f"📁 Folders: {len(folders)}\n"
        f"📄 Files: {len(files)}\n\n"
        f"*Root Directory /*\n"
    )

    root_files = get_user_files(user_id, "/")
    if not root_files and not folders:
        text += "\n📂 Empty. Upload files to get started!"
    else:
        for f in root_files[:5]:
            text += f"📄 {f['file_name']} ({format_bytes(f['file_size'])})\n"
        if len(root_files) > 5:
            text += f"... and {len(root_files) - 5} more files\n"

    keyboard = [
        [InlineKeyboardButton("📤 Upload File", callback_data="upload_file")],
        [InlineKeyboardButton("📁 My Folders", callback_data="my_folders")],
        [InlineKeyboardButton("📄 All Files", callback_data="all_files")],
    ]

    if folders:
        for folder in folders[:5]:
            folder_name = folder.rstrip("/").split("/")[-1] if folder != "/" else "Root"
            keyboard.append([InlineKeyboardButton(f"📁 {folder_name}", callback_data=f"folder:{folder}")])

    keyboard.append([InlineKeyboardButton("🔙 Back to Main Menu", callback_data=CALLBACK_BACK_MAIN)])

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def receive_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle file upload from user."""
    user_id = update.effective_user.id

    if is_banned(user_id):
        await update.message.reply_text("❌ You are banned.")
        return ConversationHandler.END

    user = get_user(user_id)

    file = None
    file_name = ""
    file_size = 0
    mime_type = ""

    if update.message.document:
        file = update.message.document
        file_name = file.file_name or "unnamed"
        file_size = file.file_size or 0
        mime_type = file.mime_type or ""
    elif update.message.photo:
        file = update.message.photo[-1]
        file_name = f"photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        file_size = file.file_size or 0
        mime_type = "image/jpeg"
    elif update.message.video:
        file = update.message.video
        file_name = file.file_name or f"video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
        file_size = file.file_size or 0
        mime_type = "video/mp4"
    elif update.message.audio:
        file = update.message.audio
        file_name = file.file_name or f"audio_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3"
        file_size = file.file_size or 0
        mime_type = "audio/mpeg"
    elif update.message.voice:
        file = update.message.voice
        file_name = f"voice_{datetime.now().strftime('%Y%m%d_%H%M%S')}.ogg"
        file_size = file.file_size or 0
        mime_type = "audio/ogg"
    else:
        await update.message.reply_text("❌ Unsupported file type. Send a document, photo, video, or audio.")
        return ConversationHandler.END

    # Check storage limit
    if user["storage_used_bytes"] + file_size > user["storage_limit_bytes"]:
        await update.message.reply_text(
            f"❌ *Storage limit exceeded!*\n\n"
            f"Current: {format_bytes(user['storage_used_bytes'])} / {format_bytes(user['storage_limit_bytes'])}\n"
            f"File size: {format_bytes(file_size)}\n\n"
            f"Please free up space or upgrade your plan.",
            parse_mode="Markdown"
        )
        return ConversationHandler.END

    try:
        # Store file reference in database
        add_file(
            file_id=file.file_id,
            file_unique_id=file.file_unique_id,
            file_name=file_name,
            file_size=file_size,
            user_id=user_id,
            message_id=update.message.message_id,
            chat_id=update.effective_chat.id,
            folder="/",
            mime=mime_type
        )

        await update.message.reply_text(
            f"✅ *File Uploaded!*\n\n"
            f"📄 {file_name}\n"
            f"📦 {format_bytes(file_size)}\n"
            f"💾 Used: {format_bytes(user['storage_used_bytes'] + file_size)} / {format_bytes(user['storage_limit_bytes'])}",
            parse_mode="Markdown"
        )

    except Exception as e:
        await update.message.reply_text(f"❌ Upload failed: {str(e)}")

    return ConversationHandler.END


async def show_all_files(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show all user files."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    files = get_all_user_files(user_id)

    if not files:
        await query.edit_message_text(
            "📂 *Your cloud storage is empty.*\n\nUse Upload to add files!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📤 Upload File", callback_data="upload_file")],
                [InlineKeyboardButton("🔙 Back to Storage", callback_data=CALLBACK_USER_STORAGE)]
            ]),
            parse_mode="Markdown"
        )
        return

    text = f"📄 *All Files ({len(files)})*\n\n"

    keyboard = []
    for f in files[:10]:
        folder_display = f['folder_path'].rstrip('/').split('/')[-1] if f['folder_path'] != '/' else '/'
        text += f"📄 {f['file_name']} ({format_bytes(f['file_size'])}) [/{folder_display}]\n"
        keyboard.append([
            InlineKeyboardButton(f"📄 {f['file_name'][:20]}", callback_data=f"file_info:{f['file_id']}")
        ])

    if len(files) > 10:
        text += f"\n... and {len(files) - 10} more files"

    keyboard.append([InlineKeyboardButton("📤 Upload File", callback_data="upload_file")])
    keyboard.append([InlineKeyboardButton("🔙 Back to Storage", callback_data=CALLBACK_USER_STORAGE)])

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def file_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show file info and options."""
    query = update.callback_query
    await query.answer()

    file_id = query.data.split(":")[1]
    file_record = get_file(file_id)

    if not file_record:
        await query.edit_message_text("❌ File not found.")
        return

    text = (
        f"📄 *File Details*\n\n"
        f"📛 Name: `{file_record['file_name']}`\n"
        f"📦 Size: {format_bytes(file_record['file_size'])}\n"
        f"📁 Folder: {file_record['folder_path']}\n"
        f"📅 Uploaded: {file_record['uploaded_at']}\n"
        f"🆔 File ID: `{file_id[:20]}...`\n"
    )

    keyboard = [
        [InlineKeyboardButton("📥 Download", callback_data=f"download:{file_id}")],
        [InlineKeyboardButton("🗑 Delete", callback_data=f"delete:{file_id}")],
        [InlineKeyboardButton("🔙 Back", callback_data="all_files")]
    ]

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def download_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Download a file to user."""
    query = update.callback_query
    await query.answer()

    file_id = query.data.split(":")[1]
    file_record = get_file(file_id)

    if not file_record:
        await query.edit_message_text("❌ File not found.")
        return

    await query.edit_message_text(f"📥 Sending file `{file_record['file_name']}`...", parse_mode="Markdown")

    try:
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=file_id,
            filename=file_record['file_name'],
            caption=f"📄 {file_record['file_name']} ({format_bytes(file_record['file_size'])})"
        )
        # Restore the menu
        await file_info(update, context)
    except Exception as e:
        await query.edit_message_text(f"❌ Failed to send file: {str(e)}")


async def delete_file_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Delete a file."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    file_id = query.data.split(":")[1]

    if delete_file(file_id, user_id):
        await query.edit_message_text("✅ File deleted successfully. 🔙 Use back button to return.")
    else:
        await query.edit_message_text("❌ Failed to delete file or file not found.")


async def upload_file_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Prompt user to upload a file."""
    query = update.callback_query
    await query.answer()

    await query.edit_message_text(
        "📤 *Upload File*\n\n"
        "Send me any file (document, photo, video, audio, voice).\n"
        "Files are stored securely in Telegram's cloud.",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Cancel", callback_data=CALLBACK_USER_STORAGE)]
        ])
    )

    return STATE_WAITING_FILE_UPLOAD


async def show_folders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's folders."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    folders = get_user_folders(user_id)

    if not folders:
        await query.edit_message_text(
            "📁 *No folders yet.*\n\n"
            "Folders are automatically created when you organize your files.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📤 Upload File", callback_data="upload_file")],
                [InlineKeyboardButton("🔙 Back", callback_data=CALLBACK_USER_STORAGE)]
            ]),
            parse_mode="Markdown"
        )
        return

    text = "📁 *Your Folders*\n\n"
    keyboard = []

    for folder in folders:
        folder_name = folder.rstrip("/").split("/")[-1] if folder != "/" else "Root"
        file_count = len(get_user_files(user_id, folder))
        text += f"📁 {folder_name} ({file_count} files)\n"
        keyboard.append([InlineKeyboardButton(f"📁 {folder_name}", callback_data=f"folder:{folder}")])

    keyboard.append([InlineKeyboardButton("🔙 Back", callback_data=CALLBACK_USER_STORAGE)])

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def browse_folder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Browse files in a specific folder."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    folder = query.data.split(":", 1)[1]

    files = get_user_files(user_id, folder)
    folder_name = folder.rstrip("/").split("/")[-1] if folder != "/" else "Root"

    if not files:
        await query.edit_message_text(
            f"📁 *{folder_name}* is empty.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Folders", callback_data="my_folders")]
            ]),
            parse_mode="Markdown"
        )
        return

    text = f"📁 *Folder: {folder_name}* ({len(files)} files)\n\n"

    keyboard = []
    for f in files[:10]:
        text += f"📄 {f['file_name']} ({format_bytes(f['file_size'])})\n"
        keyboard.append([
            InlineKeyboardButton(f"📄 {f['file_name'][:20]}", callback_data=f"file_info:{f['file_id']}")
        ])

    if len(files) > 10:
        text += f"\n... and {len(files) - 10} more files"

    keyboard.append([InlineKeyboardButton("🔙 Back to Folders", callback_data="my_folders")])

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def check_join_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Verify user has joined channels."""
    query = update.callback_query
    await query.answer()

    joined = await check_force_join(update, context)
    if joined:
        if user_exists(query.from_user.id):
            await show_main_menu(update, context)
        else:
            await query.edit_message_text(
                "✅ Thank you for joining! Use /start to register.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 Start Bot", callback_data="restart_registration")]
                ])
            )
    else:
        await query.answer("❌ You haven't joined all channels yet!", show_alert=True)
