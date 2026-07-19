#!/usr/bin/env python3
"""
Telegram Cloud Storage Bot
=========================
Complete cloud storage bot using Telegram's infrastructure.
Users can upload/download files with storage limits managed by admin.
"""

import logging
import os
import sys

from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, filters, ContextTypes
)

from config import *
from database import init_db, load_config, is_admin
from handlers import (
    start, receive_contact, callback_handler as user_callback_handler,
    my_profile, cloud_storage_menu, upload_file_start, receive_file,
    show_all_files, show_folders, file_info, download_file, delete_file_handler,
    browse_folder, check_join_callback, show_main_menu,
    STATE_WAITING_PHONE, STATE_WAITING_FILE_UPLOAD
)
from admin_handlers import (
    admin_panel_access, verify_admin_password, show_admin_menu,
    admin_callback_handler, admin_text_handler,
    STATE_WAITING_PASSWORD
)

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


def main():
    """Start the bot."""
    # Initialize database
    init_db()

    token = os.getenv("BOT_TOKEN")
    if not token or token == "YOUR_BOT_TOKEN_HERE":
        print("❌ ERROR: Please set your BOT_TOKEN environment variable.")
        print("   export BOT_TOKEN='your_token_here'")
        sys.exit(1)

    # Create application
    application = Application.builder().token(token).build()

    # ============================================================
    # REGISTRATION CONVERSATION
    # ============================================================
    registration_conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            STATE_WAITING_PHONE: [
                MessageHandler(filters.CONTACT, receive_contact),
            ],
        },
        fallbacks=[CommandHandler("start", start)],
        allow_reentry=True,
        name="registration",
    )

    # ============================================================
    # FILE UPLOAD CONVERSATION
    # ============================================================
    upload_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(upload_file_start, pattern="^upload_file$"),
        ],
        states={
            STATE_WAITING_FILE_UPLOAD: [
                MessageHandler(
                    filters.Document.ALL | filters.PHOTO | filters.VIDEO |
                    filters.AUDIO | filters.VOICE,
                    receive_file
                ),
                CallbackQueryHandler(cloud_storage_menu, pattern="^" + CALLBACK_USER_STORAGE + "$"),
            ],
        },
        fallbacks=[
            CallbackQueryHandler(cloud_storage_menu, pattern="^" + CALLBACK_USER_STORAGE + "$"),
        ],
        allow_reentry=True,
        name="file_upload",
    )

    # ============================================================
    # ADMIN AUTH CONVERSATION
    # ============================================================
    admin_auth_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(admin_panel_access, pattern="^" + CALLBACK_ADMIN_PANEL + "$"),
            CommandHandler("admin", admin_command_entry),
        ],
        states={
            STATE_WAITING_PASSWORD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, verify_admin_password),
            ],
        },
        fallbacks=[CommandHandler("start", start)],
        allow_reentry=True,
        name="admin_auth",
    )

    # ============================================================
    # REGISTER ALL HANDLERS (ORDER MATTERS!)
    # ============================================================

    # Group 0: Conversation handlers and user callbacks
    application.add_handler(registration_conv)
    application.add_handler(upload_conv)
    application.add_handler(admin_auth_conv)

    # Admin callback handler — catches all admin_* callbacks
    application.add_handler(CallbackQueryHandler(admin_callback_handler, pattern="^admin_"))

    # User callback router — catches EVERYTHING else (non-admin callbacks)
    application.add_handler(CallbackQueryHandler(user_callback_handler))

    # Admin text input handler — catches text when an admin action is active
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        admin_text_handler
    ))

    # Unknown command fallback
    application.add_handler(MessageHandler(filters.COMMAND, unknown_command))

    # Start polling
    print("🤖 Telegram Cloud Storage Bot is running...")
    config = load_config()
    print(f"👑 Owner ID: {config.get('owner_id', 'Not set — send /start to become owner')}")
    print("   Press Ctrl+C to stop.\n")

    application.run_polling(allowed_updates=Update.ALL_TYPES)


async def admin_command_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /admin command — quick access to admin panel."""
    user_id = update.effective_user.id

    if not is_admin(user_id):
        await update.message.reply_text("❌ You are not an admin.")
        return ConversationHandler.END

    config = load_config()
    if not config.get("admin_password"):
        config["admin_password"] = "admin123"
        save_config(config)

    await update.message.reply_text(
        "🔐 *Admin Access*\n\n"
        "Please enter your admin password:",
        parse_mode="Markdown"
    )
    return STATE_WAITING_PASSWORD


async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle unknown commands."""
    await update.message.reply_text("❌ Unknown command. Use /start to begin.")


if __name__ == "__main__":
    main()
