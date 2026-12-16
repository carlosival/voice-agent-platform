import logging
from dataclasses import dataclass
from uuid import UUID

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from src.persistence.models import UserPublicKey
from src.repositories.pk_repo import PKRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PublicKeyCredentials:
    id: UUID
    public_key: str
    private_key: str

def _generate_key_pair() -> tuple[str, str]:

        private_key = Ed25519PrivateKey.generate()
        public_key = private_key.public_key()

        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )

        public_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

        return (
            f"ed25519_pk_{public_bytes.hex()}",
            f"ed25519_sk_{private_bytes.hex()}",
        )

class PublicKeyService:

    def __init__(self, repo: PKRepository):
        self.repo = repo

    
    async def create_public_key(
        self,
        user_id: UUID,
    ) -> PublicKeyCredentials:

        public_key, private_key = _generate_key_pair()

        # Construct the persistence model in the service.
        pk = UserPublicKey(
            user_id=user_id,
            public_key_body=public_key,
            is_active=True,
        )

        # Repository only persists the model.
        pk = await self.repo.create_public_key(pk)

        logger.info(
            "Created public key id=%s for user_id=%s",
            pk.id,
            user_id,
        )

        return PublicKeyCredentials(
            id=pk.id,
            public_key=public_key,
            private_key=private_key,
        )