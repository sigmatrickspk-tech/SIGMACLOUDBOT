import re
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database import *
from config import *
from handlers import format_bytes, get_main_keyboard, show_main_menu


# ============================================================
# ADMIN AUTHENTICATION
# ============================================================

async def admin_panel_access(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Authenticate admin access with password."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id

    if not is_admin(user_id):
        await query.edit_message_text("❌ You are not authorized as an admin.")
        return

    config = load_config()

    if not config.get("admin_password"):
        config["admin_password"] = "admin123"
        save_config(config)
        await query.edit_message_text(
            "🔐 *Admin Panel*\n\n"
            "Default password: `admin123`\n"
            "Please enter your admin password:",
            parse_mode="Markdown"
        )
        return STATE_WAITING_PASSWORD

    await query.edit_message_text(
        "🔐 *Admin Panel*\n\n"
        "Please enter your admin password:",
        parse_mode="Markdown"
    )
    return STATE_WAITING_PASSWORD


async def verify_admin_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Verify admin password."""
    user_id = update.effective_user.id
    password = update.message.text.strip()

    config = load_config()

    if password == config.get("admin_password"):
        await update.message.reply_text("✅ *Access granted!*", parse_mode="Markdown")
        await show_admin_menu(update, context)
    else:
        await update.message.reply_text("❌ *Wrong password!* Try again.", parse_mode="Markdown")
        return STATE_WAITING_PASSWORD  # Stay in password state

    return ConversationHandler.END


# ============================================================
# ADMIN MENU
# ============================================================

async def show_admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show admin main menu."""
    user_id = update.effective_user.id

    if not is_admin(user_id):
        text = "❌ Unauthorized access."
        if update.message:
            await update.message.reply_text(text)
        elif update.callback_query:
            await update.callback_query.edit_message_text(text)
        return

    text = (
        "⚙️ *Admin Panel*\n\n"
        "Select an option below:"
    )

    keyboard = [
        [InlineKeyboardButton("👥 User Management", callback_data="admin_users")],
        [InlineKeyboardButton("💾 Plan Management", callback_data="admin_plans")],
        [InlineKeyboardButton("📢 Force Join Channels", callback_data="admin_channels")],
        [InlineKeyboardButton("👤 Admin Management", callback_data="admin_admins")],
        [InlineKeyboardButton("📂 View User Data", callback_data="admin_view_data")],
        [InlineKeyboardButton("🔑 Change Password", callback_data="admin_change_pwd")],
        [InlineKeyboardButton("📊 Bot Stats", callback_data="admin_stats")],
        [InlineKeyboardButton("🔙 Back to Main Menu", callback_data="back_main")],
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    if update.message:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    elif update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")


# ============================================================
# ADMIN CALLBACK HANDLER
# ============================================================

async def admin_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Route ALL admin callback queries (pattern ^admin_)."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if not is_admin(user_id):
        await query.edit_message_text("❌ Unauthorized.")
        return

    # ---- MENU NAVIGATION ----
    if data == "admin_users":
        await admin_user_management(query)
    elif data == "admin_plans":
        await admin_plan_management(query)
    elif data == "admin_channels":
        await admin_channel_management(query)
    elif data == "admin_admins":
        await admin_admin_management(query)
    elif data == "admin_view_data":
        await admin_view_data_start(query)
    elif data == "admin_change_pwd":
        await admin_change_password_start(query)
    elif data == "admin_stats":
        await admin_stats(query)
    elif data == "admin_back":
        # Return to admin main menu
        await show_admin_menu(update, context)

    # ---- USER MANAGEMENT ACTIONS ----
    elif data == "admin_ban_user":
        context.user_data["admin_action"] = "ban"
        await query.edit_message_text("🚫 Enter the User ID to ban:", parse_mode="Markdown")
    elif data == "admin_unban_user":
        context.user_data["admin_action"] = "unban"
        await query.edit_message_text("✅ Enter the User ID to unban:", parse_mode="Markdown")
    elif data == "admin_view_user":
        context.user_data["admin_action"] = "view_user"
        await query.edit_message_text("🔍 Enter User ID to view info:", parse_mode="Markdown")
    elif data == "admin_give_storage":
        context.user_data["admin_action"] = "give_storage_user"
        await query.edit_message_text("💾 Enter User ID to give storage:", parse_mode="Markdown")
    elif data == "admin_list_users":
        await admin_list_users(query)

    # ---- PLAN MANAGEMENT ----
    elif data == "admin_add_plan":
        context.user_data["admin_action"] = "add_plan_name"
        await query.edit_message_text("📋 Enter plan name:", parse_mode="Markdown")
    elif data.startswith("admin_del_plan:"):
        plan_id = int(data.split(":")[1])
        delete_plan(plan_id)
        await query.edit_message_text("✅ Plan deleted!")
        await admin_plan_management(query)

    # ---- CHANNEL MANAGEMENT ----
    elif data == "admin_add_channel":
        context.user_data["admin_action"] = "add_channel"
        await query.edit_message_text(
            "📢 Enter channel ID or username:\n\n"
            "Examples:\n"
            "`@my_channel`\n"
            "`-1001234567890`",
            parse_mode="Markdown"
        )
    elif data.startswith("admin_del_chan:"):
        channel_id = data.split(":", 1)[1]
        remove_channel(channel_id)
        await query.edit_message_text("✅ Channel removed!")
        await admin_channel_management(query)

    # ---- ADMIN MANAGEMENT ----
    elif data == "admin_add_admin":
        context.user_data["admin_action"] = "add_admin"
        await query.edit_message_text("👤 Enter User ID to add as admin:", parse_mode="Markdown")
    elif data.startswith("admin_remove_admin:"):
        uid = int(data.split(":")[1])
        config = load_config()
        if uid == config.get("owner_id"):
            await query.edit_message_text("❌ Cannot remove the Owner.")
            return
        remove_admin(uid)
        await query.edit_message_text("✅ Admin removed!")
        await admin_admin_management(query)

    # ---- VIEW USER FILES ----
    elif data.startswith("admin_view_files:"):
        uid = int(data.split(":")[1])
        await view_user_files(query, uid)


# ============================================================
# SUB-MENU DISPLAY FUNCTIONS
# ============================================================

async def admin_user_management(query):
    """Show user management menu."""
    text = "👥 *User Management*\n\nManage users of the bot."
    keyboard = [
        [InlineKeyboardButton("📋 List All Users", callback_data="admin_list_users")],
        [InlineKeyboardButton("🚫 Ban User", callback_data="admin_ban_user")],
        [InlineKeyboardButton("✅ Unban User", callback_data="admin_unban_user")],
        [InlineKeyboardButton("🔍 View User Info", callback_data="admin_view_user")],
        [InlineKeyboardButton("💾 Give Storage", callback_data="admin_give_storage")],
        [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")],
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def admin_list_users(query):
    """Show paginated list of all users."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users ORDER BY joined_date DESC LIMIT 50")
    rows = c.fetchall()
    conn.close()

    if not rows:
        await query.edit_message_text("📋 No users registered yet.")
        return

    text = f"📋 *Users ({min(len(rows), 50)}+)*\n\n"
    for row in rows:
        user = dict(row)
        status = "✅" if not user["is_banned"] else "❌"
        pct = (user["storage_used_bytes"] / user["storage_limit_bytes"] * 100) if user["storage_limit_bytes"] > 0 else 0
        text += f"{status} `{user['user_id']}` | {user['first_name'] or 'N/A'} | {format_bytes(user['storage_used_bytes'])}/{format_bytes(user['storage_limit_bytes'])} ({pct:.0f}%)\n"

    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_users")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def admin_plan_management(query):
    """Show plan management menu."""
    plans = get_plans()
    text = "💾 *Plan Management*\n\n"
    if plans:
        for p in plans:
            text += f"• {p['name']}: {format_bytes(p['storage_bytes'])} — ${p['price']:.2f}/{p['duration_days']} days\n"
    else:
        text += "No plans available."

    keyboard = [[InlineKeyboardButton("➕ Add New Plan", callback_data="admin_add_plan")]]
    for p in plans:
        keyboard.append([
            InlineKeyboardButton(f"🗑 Delete {p['name']}", callback_data=f"admin_del_plan:{p['plan_id']}")
        ])
    keyboard.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def admin_channel_management(query):
    """Show channel management menu."""
    channels = get_channels()
    text = "📢 *Force Join Channels*\n\n"
    if channels:
        for ch in channels:
            text += f"• {ch['title'] or 'N/A'} (@{ch['channel_username'] or 'N/A'}) — ID: {ch['channel_id']}\n"
    else:
        text += "No channels configured."

    keyboard = [[InlineKeyboardButton("➕ Add Channel", callback_data="admin_add_channel")]]
    for ch in channels:
        keyboard.append([
            InlineKeyboardButton(f"🗑 Remove {ch['title'] or ch['channel_id']}",
                                 callback_data=f"admin_del_chan:{ch['channel_id']}")
        ])
    keyboard.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def admin_admin_management(query):
    """Show admin management menu."""
    admins = get_all_admins()
    config = load_config()
    owner_id = config.get("owner_id")

    text = "👤 *Admin Management*\n\n"
    for a in admins:
        role = "👑 Owner" if a["user_id"] == owner_id else "🛡️ Admin"
        user_info = get_user(a["user_id"])
        name = user_info["first_name"] if user_info else "Unknown"
        text += f"{role}: `{a['user_id']}` ({name}) — added: {a['added_date']}\n"

    keyboard = [[InlineKeyboardButton("➕ Add Admin", callback_data="admin_add_admin")]]
    for a in admins:
        if a["user_id"] != owner_id:
            keyboard.append([
                InlineKeyboardButton(f"🗑 Remove `{a['user_id']}`",
                                     callback_data=f"admin_remove_admin:{a['user_id']}")
            ])
    keyboard.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def admin_view_data_start(query):
    """Start view user data flow."""
    # Get the callback context from the query
    await query.edit_message_text(
        "📂 *View User Data*\n\n"
        "Enter a User ID to view their stored files:",
        parse_mode="Markdown"
    )
    # Note: admin_action is set in admin_callback_handler before this is called


async def view_user_files(query, view_user_id):
    """Show all files of a specific user."""
    user = get_user(view_user_id)
    if not user:
        await query.edit_message_text(f"❌ User `{view_user_id}` not found.", parse_mode="Markdown")
        return

    files = get_all_user_files(view_user_id)

    text = (
        f"📂 *User Data: `{view_user_id}`*\n\n"
        f"👤 {user['first_name'] or 'N/A'} @{user['username'] or 'N/A'}\n"
        f"📱 Phone: `{user['phone'] or 'N/A'}`\n"
        f"💾 Used: {format_bytes(user['storage_used_bytes'])} / {format_bytes(user['storage_limit_bytes'])}\n"
        f"📄 Total files: {len(files)}\n\n"
    )

    if files:
        for f in files:
            text += f"📄 {f['file_name']} ({format_bytes(f['file_size'])}) — /{f['folder_path'].strip('/')}\n"
    else:
        text += "No files stored."

    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_users")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def admin_change_password_start(query):
    """Start password change process."""
    await query.edit_message_text(
        "🔑 *Change Admin Password*\n\n"
        "Enter your new admin password (min 4 characters):",
        parse_mode="Markdown"
    )


async def admin_stats(query):
    """Show bot statistics."""
    conn = get_connection()
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM users")
    total_users = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
    banned_users = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM files")
    total_files = c.fetchone()[0]

    c.execute("SELECT COALESCE(SUM(file_size), 0) FROM files")
    total_storage = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM admins")
    total_admins = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM channels")
    total_channels = c.fetchone()[0]

    conn.close()

    text = (
        "📊 *Bot Statistics*\n\n"
        f"👥 Total Users: {total_users}\n"
        f"🚫 Banned Users: {banned_users}\n"
        f"🛡️ Admins: {total_admins}\n"
        f"📄 Total Files: {total_files}\n"
        f"💾 Total Storage Used: {format_bytes(total_storage)}\n"
        f"📢 Force Join Channels: {total_channels}\n"
    )

    keyboard = [[InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# ============================================================
# ADMIN TEXT INPUT HANDLER
# ============================================================

async def admin_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle ALL text inputs from admin panel."""
    user_id = update.effective_user.id

    if not is_admin(user_id):
        return

    action = context.user_data.get("admin_action")
    if not action:
        return

    text = update.message.text.strip()

    # ============ BAN USER ============
    if action == "ban":
        try:
            target_id = int(text)
            user = get_user(target_id)
            if not user:
                await update.message.reply_text(f"❌ User `{target_id}` not found in database.", parse_mode="Markdown")
            else:
                update_user(target_id, is_banned=1)
                await update.message.reply_text(f"✅ User `{target_id}` has been **banned**.", parse_mode="Markdown")
        except ValueError:
            await update.message.reply_text("❌ Invalid User ID. Use numbers only.")
        context.user_data.pop("admin_action", None)
        return

    # ============ UNBAN USER ============
    elif action == "unban":
        try:
            target_id = int(text)
            update_user(target_id, is_banned=0)
            await update.message.reply_text(f"✅ User `{target_id}` has been **unbanned**.", parse_mode="Markdown")
        except ValueError:
            await update.message.reply_text("❌ Invalid User ID. Use numbers only.")
        context.user_data.pop("admin_action", None)
        return

    # ============ VIEW USER INFO ============
    elif action == "view_user":
        try:
            target_id = int(text)
            user = get_user(target_id)
            if user:
                files = get_all_user_files(target_id)
                resp = (
                    f"🔍 *User Info: `{target_id}`*\n\n"
                    f"📱 Phone: `{user['phone'] or 'N/A'}`\n"
                    f"👤 Username: @{user['username'] or 'N/A'}\n"
                    f"📛 Name: {user['first_name'] or ''} {user['last_name'] or ''}\n"
                    f"📅 Joined: {user['joined_date']}\n"
                    f"🚫 Banned: {'Yes' if user['is_banned'] else 'No'}\n"
                    f"💾 Used: {format_bytes(user['storage_used_bytes'])} / {format_bytes(user['storage_limit_bytes'])}\n"
                    f"📄 Files Stored: {len(files)}\n"
                )
                keyboard = [[InlineKeyboardButton("📂 View Their Files", callback_data=f"admin_view_files:{target_id}")]]
                await update.message.reply_text(resp, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
            else:
                await update.message.reply_text(f"❌ User `{target_id}` not found.", parse_mode="Markdown")
        except ValueError:
            await update.message.reply_text("❌ Invalid User ID.")
        context.user_data.pop("admin_action", None)
        return

    # ============ GIVE STORAGE (Step 1: User ID) ============
    elif action == "give_storage_user":
        try:
            target_id = int(text)
            user = get_user(target_id)
            if not user:
                await update.message.reply_text(f"❌ User `{target_id}` not found.", parse_mode="Markdown")
                context.user_data.pop("admin_action", None)
                return
            context.user_data["give_storage_user_id"] = target_id
            context.user_data["admin_action"] = "give_storage_amount"
            current = format_bytes(user["storage_limit_bytes"])
            await update.message.reply_text(
                f"💾 Current limit for `{target_id}`: {current}\n"
                "Enter new storage amount (e.g., `1GB`, `500MB`, `2TB`):",
                parse_mode="Markdown"
            )
        except ValueError:
            await update.message.reply_text("❌ Invalid User ID.")
            context.user_data.pop("admin_action", None)
        return

    # ============ GIVE STORAGE (Step 2: Amount) ============
    elif action == "give_storage_amount":
        target_id = context.user_data.get("give_storage_user_id")
        try:
            amount = parse_storage_string(text)
            if amount <= 0:
                raise ValueError
            update_user(target_id, storage_limit_bytes=amount)
            await update.message.reply_text(
                f"✅ User `{target_id}` now has **{format_bytes(amount)}** storage limit.",
                parse_mode="Markdown"
            )
        except:
            await update.message.reply_text("❌ Invalid format. Use like: `1GB`, `500MB`, `2TB`", parse_mode="Markdown")
        context.user_data.pop("admin_action", None)
        context.user_data.pop("give_storage_user_id", None)
        return

    # ============ ADD PLAN (Step 1: Name) ============
    elif action == "add_plan_name":
        context.user_data["plan_name"] = text
        context.user_data["admin_action"] = "add_plan_storage"
        await update.message.reply_text("📦 Enter storage size (e.g., `5GB`, `1TB`):", parse_mode="Markdown")
        return

    # ============ ADD PLAN (Step 2: Storage) ============
    elif action == "add_plan_storage":
        try:
            storage = parse_storage_string(text)
            context.user_data["plan_storage"] = storage
            context.user_data["admin_action"] = "add_plan_price"
            await update.message.reply_text("💰 Enter price in USD (e.g., `9.99`):", parse_mode="Markdown")
        except:
            await update.message.reply_text("❌ Invalid. Use like: `5GB`, `1TB`")
        return

    # ============ ADD PLAN (Step 3: Price) ============
    elif action == "add_plan_price":
        try:
            price = float(text)
            context.user_data["plan_price"] = price
            context.user_data["admin_action"] = "add_plan_days"
            await update.message.reply_text("📅 Enter duration in days (e.g., `30`):", parse_mode="Markdown")
        except ValueError:
            await update.message.reply_text("❌ Invalid price. Use like: `9.99`")
        return

    # ============ ADD PLAN (Step 4: Days — Final) ============
    elif action == "add_plan_days":
        try:
            days = int(text)
            name = context.user_data.get("plan_name", "Custom Plan")
            storage = context.user_data.get("plan_storage", 1073741824)
            price = context.user_data.get("plan_price", 0)
            add_plan(name, storage, price, days)
            await update.message.reply_text(f"✅ Plan **'{name}'** added successfully!", parse_mode="Markdown")
        except ValueError:
            await update.message.reply_text("❌ Invalid. Enter a number like `30`.")
        context.user_data.pop("admin_action", None)
        context.user_data.pop("plan_name", None)
        context.user_data.pop("plan_storage", None)
        context.user_data.pop("plan_price", None)
        return

    # ============ ADD CHANNEL ============
    elif action == "add_channel":
        channel_input = text.strip()
        try:
            if channel_input.startswith("-100"):
                chat = await context.bot.get_chat(chat_id=int(channel_input))
            else:
                username = channel_input.lstrip("@")
                chat = await context.bot.get_chat(chat_id=f"@{username}")

            add_channel(str(chat.id), chat.username or "", chat.title or "")
            await update.message.reply_text(
                f"✅ Channel added!\n"
                f"📢 {chat.title}\n"
                f"🆔 `{chat.id}`\n"
                f"🔗 @{chat.username or 'N/A'}",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Failed: {str(e)}")
        context.user_data.pop("admin_action", None)
        return

    # ============ ADD ADMIN ============
    elif action == "add_admin":
        try:
            target_id = int(text)
            if user_exists(target_id):
                add_admin(target_id, user_id)
                await update.message.reply_text(f"✅ User `{target_id}` is now an admin!", parse_mode="Markdown")
            else:
                await update.message.reply_text(
                    f"❌ User `{target_id}` hasn't used the bot yet. They must /start first.",
                    parse_mode="Markdown"
                )
        except ValueError:
            await update.message.reply_text("❌ Invalid User ID.")
        context.user_data.pop("admin_action", None)
        return

    # ============ CHANGE PASSWORD ============
    elif action == "change_password":
        if len(text) < 4:
            await update.message.reply_text("❌ Password must be at least 4 characters.")
            return
        config = load_config()
        config["admin_password"] = text
        save_config(config)
        await update.message.reply_text("✅ *Admin password changed successfully!*", parse_mode="Markdown")
        context.user_data.pop("admin_action", None)
        return

    # ============ VIEW USER DATA (by entering ID) ============
    elif action == "view_data_user":
        try:
            target_id = int(text)
            user = get_user(target_id)
            if user:
                files = get_all_user_files(target_id)
                resp = (
                    f"📂 *User Data: `{target_id}`*\n\n"
                    f"👤 {user['first_name'] or 'N/A'} @{user['username'] or 'N/A'}\n"
                    f"📱 Phone: `{user['phone'] or 'N/A'}`\n"
                    f"💾 Used: {format_bytes(user['storage_used_bytes'])} / {format_bytes(user['storage_limit_bytes'])}\n"
                    f"📄 Total files: {len(files)}\n\n"
                )
                if files:
                    for f in files:
                        resp += f"📄 {f['file_name']} ({format_bytes(f['file_size'])}) — /{f['folder_path'].strip('/')}\n"
                else:
                    resp += "No files stored."
                await update.message.reply_text(resp, parse_mode="Markdown")
            else:
                await update.message.reply_text(f"❌ User `{target_id}` not found.", parse_mode="Markdown")
        except ValueError:
            await update.message.reply_text("❌ Invalid User ID.")
        context.user_data.pop("admin_action", None)
        return


# ============================================================
# HELPER: Parse storage string
# ============================================================

def parse_storage_string(text):
    """Parse storage string like '1GB', '500MB', '2TB' into bytes."""
    text = text.strip().upper()
    match = re.match(r"^(\d+(?:\.\d+)?)\s*(B|KB|MB|GB|TB)?$", text)
    if not match:
        raise ValueError("Invalid format")

    value = float(match.group(1))
    unit = match.group(2) or "GB"

    multipliers = {
        "B": 1,
        "KB": 1024,
        "MB": 1024 * 1024,
        "GB": 1024 * 1024 * 1024,
        "TB": 1024 * 1024 * 1024 * 1024,
    }

    return int(value * multipliers[unit])
