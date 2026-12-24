
import logging
from uuid import UUID

from src.persistence.models import User
from src.persistence.repositories import UserRepository

logger = logging.getLogger(__name__)


class UserService:

    def __init__(self, repo: UserRepository):
        self.repo = repo

    async def create_user(self, email: str) -> User:
        email = email.strip().lower()

        if not email:
            raise ValueError("Email cannot be empty.")

        if len(email) > 255:
            raise ValueError("Email cannot exceed 255 characters.")

        user = User(email=email)

        return await self.repo.create_user(user)

    async def get_user(self, user_id: UUID) -> User | None:
        return await self.repo.get_by_id(user_id)

    async def get_user_by_email(self, email: str) -> User | None:
        return await self.repo.get_by_email(email.strip().lower())

    async def list_users(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> list[User]:
        if not 1 <= limit <= 500:
            raise ValueError("Limit must be between 1 and 500.")

        if offset < 0:
            raise ValueError("Offset cannot be negative.")

        return await self.repo.list_users(
            limit=limit,
            offset=offset,
        )

    async def delete_user(self, user_id: UUID) -> None:
        user = await self.repo.get_by_id(user_id)

        if user is None:
            raise ValueError(f"User not found: {user_id}")

        await self.repo.delete_user(user)
