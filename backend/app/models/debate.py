from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Debate(db.Model):
    __tablename__ = "debates"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    topic = db.Column(db.Text, nullable=False)
    rounds = db.Column(db.Integer, nullable=False, default=2)
    status = db.Column(db.String(20), nullable=False, default="pending")
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    completed_at = db.Column(db.DateTime, nullable=True)
    proponent_llm = db.Column(db.String(100), nullable=True)
    opponent_llm = db.Column(db.String(100), nullable=True)
    proponent_api_key = db.Column(db.String(200), nullable=True)
    opponent_api_key = db.Column(db.String(200), nullable=True)
    proponent_api_base = db.Column(db.String(200), nullable=True)
    opponent_api_base = db.Column(db.String(200), nullable=True)
    enable_search = db.Column(db.Boolean, nullable=False, default=True)
    audiences_json = db.Column(db.Text, nullable=True)

    outputs = db.relationship(
        "AgentOutput", backref="debate", lazy="dynamic", cascade="all, delete-orphan"
    )
    votes = db.relationship(
        "VoteRecord", backref="debate", lazy="dynamic", cascade="all, delete-orphan"
    )

    def to_dict(self):
        import json as _json

        outputs = [o.to_dict() for o in self.outputs.order_by(AgentOutput.id)]
        votes = [v.to_dict() for v in self.votes.order_by(VoteRecord.id)]
        audiences = []
        if self.audiences_json:
            try:
                audiences = _json.loads(self.audiences_json)
            except Exception:
                pass
        return {
            "id": self.id,
            "topic": self.topic,
            "rounds": self.rounds,
            "status": self.status,
            "proponent_llm": self.proponent_llm,
            "opponent_llm": self.opponent_llm,
            "enable_search": self.enable_search,
            "audiences": audiences,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
            "outputs": outputs,
            "votes": votes,
        }


class AgentOutput(db.Model):
    __tablename__ = "agent_outputs"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    debate_id = db.Column(db.Integer, db.ForeignKey("debates.id"), nullable=False)
    agent_name = db.Column(db.String(80), nullable=False)
    agent_role = db.Column(db.String(40), nullable=False)
    phase = db.Column(db.String(30), nullable=False)
    round_num = db.Column(db.Integer, nullable=True)
    content = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self):
        return {
            "id": self.id,
            "debate_id": self.debate_id,
            "agent_name": self.agent_name,
            "agent_role": self.agent_role,
            "phase": self.phase,
            "round_num": self.round_num,
            "content": self.content,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class VoteRecord(db.Model):
    __tablename__ = "vote_records"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    debate_id = db.Column(db.Integer, db.ForeignKey("debates.id"), nullable=False)
    voter_name = db.Column(db.String(80), nullable=False)
    voter_llm = db.Column(db.String(100), nullable=False)
    round_num = db.Column(db.Integer, nullable=False, default=0)
    pro_votes = db.Column(db.Integer, nullable=False, default=0)
    con_votes = db.Column(db.Integer, nullable=False, default=0)
    reasoning = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self):
        return {
            "id": self.id,
            "debate_id": self.debate_id,
            "voter_name": self.voter_name,
            "voter_llm": self.voter_llm,
            "round_num": self.round_num,
            "pro_votes": self.pro_votes,
            "con_votes": self.con_votes,
            "reasoning": self.reasoning,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
