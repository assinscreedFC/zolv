from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Imports en fin de fichier pour éviter les imports circulaires
# Alembic et l'ORM ont besoin de voir tous les modèles via ce module
from src.models.document import Document  # noqa: E402, F401
from src.models.chunk import Chunk  # noqa: E402, F401
from src.models.conversation import Conversation  # noqa: E402, F401
from src.models.message import Message  # noqa: E402, F401
from src.models.channel_id import ChannelIdMapping  # noqa: E402, F401
from src.models.email_recipient import EmailReplyRecipient  # noqa: E402, F401
from src.models.feedback_log import FeedbackLog  # noqa: E402, F401
from src.models.system_config import SystemConfig  # noqa: E402, F401

__all__ = [
    "Base",
    "Document",
    "Chunk",
    "Conversation",
    "Message",
    "ChannelIdMapping",
    "EmailReplyRecipient",
    "FeedbackLog",
    "SystemConfig",
]
