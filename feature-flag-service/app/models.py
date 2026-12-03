"""SQLAlchemy ORM models."""
import json
from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime
from sqlalchemy.sql import func

from app.database import Base


class FeatureFlag(Base):
    __tablename__ = "feature_flags"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String, default="")
    enabled = Column(Boolean, default=False, nullable=False)
    rollout_percentage = Column(Integer, default=0, nullable=False)  # 0-100

    # Targeting rules stored as JSON text:
    # {
    #   "user_ids": ["123", "456"],       -> always enabled for these user ids
    #   "environments": ["staging"]        -> flag only active in these environments
    #                                          (empty/null means "all environments")
    # }
    targeting_rules = Column(Text, default="{}")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def get_targeting_rules(self) -> dict:
        try:
            return json.loads(self.targeting_rules or "{}")
        except (json.JSONDecodeError, TypeError):
            return {}

    def set_targeting_rules(self, rules: dict):
        self.targeting_rules = json.dumps(rules or {})
