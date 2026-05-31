from asgiref.sync import sync_to_async

from django.conf import settings
from django.core.management.base import BaseCommand

from telegram import Update
from telegram.error import Conflict
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from notifications.services import link_telegram_by_code


class Command(BaseCommand):
    help = "Run Telegram bot for linking user profiles"

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.message:
            return

        await update.message.reply_text(
            "Assalomu alaykum!\n\n"
            "Please send the 6-digit code shown in your website account."
        )

    async def handle_code(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.message:
            return

        code = update.message.text.strip()

        if not code.isdigit() or len(code) != 6:
            await update.message.reply_text("Please send a valid 6-digit code.")
            return

        chat_id = update.effective_chat.id
        username = update.effective_user.username or ""

        try:
            success, message = await sync_to_async(link_telegram_by_code)(
                code=code,
                chat_id=chat_id,
                telegram_username=username,
            )

            await update.message.reply_text(message)

        except Exception as error:
            await update.message.reply_text(
                "Something went wrong while linking your Telegram account."
            )

            self.stderr.write(
                self.style.ERROR(f"Telegram link error: {error}")
            )

    async def error_handler(self, update: object, context: ContextTypes.DEFAULT_TYPE):
        error = context.error

        if isinstance(error, Conflict):
            self.stderr.write(
                self.style.ERROR(
                    "Telegram conflict: another bot instance is already running. "
                    "Stop the other process and run this command again."
                )
            )
            return

        self.stderr.write(
            self.style.ERROR(f"Telegram bot error: {error}")
        )

    def handle(self, *args, **options):
        token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")

        if not token:
            self.stderr.write(
                self.style.ERROR("TELEGRAM_BOT_TOKEN is not configured.")
            )
            return

        self.stdout.write(
            self.style.SUCCESS("Starting Telegram bot...")
        )

        app = ApplicationBuilder().token(token).build()

        app.add_handler(CommandHandler("start", self.start))
        app.add_handler(
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                self.handle_code,
            )
        )

        app.add_error_handler(self.error_handler)

        app.run_polling(
            drop_pending_updates=True,
            allowed_updates=Update.ALL_TYPES,
        )