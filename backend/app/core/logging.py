import logging
import sys


def setup_logging(level: str = "INFO") -> None:
    """Mengatur format logging aplikasi tanpa mencetak kredensial atau header sensitif."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    # Kurangi log library eksternal agar token/header HTTP dan query DB tidak bocor ke console
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
