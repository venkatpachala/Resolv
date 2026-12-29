"""Keep OAuth callback query strings out of Uvicorn request logs."""
import logging

from identity.google_auth import CALLBACK_PATH


class GoogleCallbackQueryFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            path, _, _ = args[2].partition("?")
            if path == CALLBACK_PATH:
                record.args = (*args[:2], path, *args[3:])
        return True


def install_google_callback_filters() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, GoogleCallbackQueryFilter) for item in logger.filters):
        logger.addFilter(GoogleCallbackQueryFilter())
