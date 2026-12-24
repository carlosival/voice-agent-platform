import logging, uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from typing import Optional
from src.persistence.models import UserPublicKey, UserAgentAssociation

logger = logging.getLogger(__name__)

class PKRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_public_key(
        self,
        public_key: UserPublicKey,
    ) -> UserPublicKey:
        """Create a new identity record."""
        self.db.add(public_key)
        await self.db.flush()

        logger.info("Created identity %s", public_key.id)
        return public_key

    async def get_public_key_by_id(
        self,
        identity_id: uuid.UUID,
    ) -> Optional[UserPublicKey]:
        result = await self.db.execute(
            select(UserPublicKey).where(
                UserPublicKey.id == identity_id
            )
        )
        return result.scalar_one_or_none()

    async def list_public_keys_by_user(
        self,
        user_id: uuid.UUID,
    ) -> list[UserPublicKey]:
        result = await self.db.execute(
            select(UserPublicKey)
            .where(UserPublicKey.user_id == user_id)
            .order_by(UserPublicKey.created_at.desc())
        )
        return list(result.scalars().all())

    async def update_public_key(
        self,
        identity_id: uuid.UUID,
        public_key: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Optional[UserPublicKey]:
        """
        Update mutable identity fields only.

        identity_id and user_id are never changed.
        """
        identity = await self.get_public_key_by_id(identity_id)

        if identity is None:
            return None

        if public_key is not None:
            identity.public_key = public_key

        if is_active is not None:
            identity.is_active = is_active

        await self.db.flush()

        logger.info("Updated identity %s", identity_id)
        return identity

    async def delete_public_key(
        self,
        identity_id: uuid.UUID,
    ) -> bool:
        identity = await self.get_public_key_by_id(identity_id)

        if identity is None:
            return False

        await self.db.delete(identity)
        await self.db.flush()

        logger.info("Deleted identity %s", identity_id)
        return True


    async def check_pk(self, pk: str, client_origin: str) -> Optional[UserPublicKey]:
        try:
            logger.info(f"Checking PK: {pk} for client origin: {client_origin}")
            async with self.db.begin():
                # 1. Look up the key and confirm domain authorization
                stmt = (select(UserPublicKey,UserAgentAssociation)
                    .join(UserAgentAssociation, UserAgentAssociation.public_key_id == UserPublicKey.id)
                    .where(
                        UserPublicKey.public_key_body == pk,
                        UserPublicKey.is_active.is_(True),
                        UserAgentAssociation.allowed_domains.contains([client_origin]),
                    )
                )
                result = await self.db.execute(stmt)          
                public_key_record = result.scalars().one_or_none()  

                return public_key_record
        except Exception as e:
            logger.error(f"Error checking PK: {e}")
            return None


# ── CLI TEST ─────────────────────────────────────────────────────────
# docker exec -it -e PUBLIC_KEY="ed25519_pk_2befacdaecfcce60875c3eff417f8338" -e CLIENT_ORIGIN="localhost" gateway python3 -m src.persistence.repositories.pk_repo

if __name__ == "__main__":
    import asyncio
    import os
    from src.clients.postgres_db import get_async_session  # adjust import to your project

    logging.basicConfig(level=logging.DEBUG)

    pk = os.environ["PUBLIC_KEY"]
    client_origin = os.environ["CLIENT_ORIGIN"]

    async def main():
        async with get_async_session() as db:
            repo = PKRepository(db)
            result = await repo.check_pk(
                pk=pk,
                client_origin=client_origin
            )
            if result:
                print("✅ Found:", result)
            else:
                print("❌ Not found or inactive")

    asyncio.run(main())
        