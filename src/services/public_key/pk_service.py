import logging
from dataclasses import dataclass
from uuid import UUID
from typing import Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from src.persistence.models import UserPublicKey
from src.persistence.repositories.pk_repo import PKRepository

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


    async def rotate_public_key(
        self,
        identity_id: UUID,
    ) -> Optional[PublicKeyCredentials]:
        """
        Generate a new key pair and replace the public key
        on the existing identity record.

        The identity ID, user ID and active status remain unchanged.
        """
        identity = await self.repository.get_public_key_by_id(
            identity_id
        )

        if identity is None:
            return None

        public_key, private_key = self._generate_key_pair()

        updated = await self.repository.update_public_key(
            identity_id=identity_id,
            public_key=public_key,
        )

        if updated is None:
            return None

        return self._credentials(updated, private_key)

    async def set_active(
        self,
        identity_id: UUID,
        is_active: bool,
    ) -> Optional[UserPublicKey]:
        return await self.repository.update_public_key(
            identity_id=identity_id,
            is_active=is_active,
        )

    async def list_user_identities(
        self,
        user_id: UUID,
    ) -> list[UserPublicKey]:
        return await self.repository.list_public_keys_by_user(user_id)

    async def delete_public_key(
        self,
        identity_id: UUID,
    ) -> bool:
        return await self.repository.delete_public_key(identity_id)    