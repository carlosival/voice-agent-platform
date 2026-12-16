
from src.persistence.models import Agent

class AgentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_agent(self, agent: Agent) -> Agent:
        """Persist a new Tool and return it with DB-generated fields populated."""
        try:
            self.db.add(agent)
            await self.db.commit()
            await self.db.refresh(agent)
            logger.info("Created tool %s", agent.id)
            return agent
        except IntegrityError:
            await self.db.rollback()
            logger.exception("Integrity error while creating agent %s", agent.id)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error while creating tool")
            raise
