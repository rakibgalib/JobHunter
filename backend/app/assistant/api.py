import threading
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..db import Approval, Search
from ..profile import claude
from ..queries import columns, delete_search
from . import agent
from .tools import Toolbox


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    answer: str = Field("", max_length=2000)


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api")
    state = {"conversation": agent.Conversation()}  # one user, kept until restart or clear
    busy = threading.Lock()

    @api.get("/assistant")
    def history():
        return {"available": claude.available(), "model": claude.model(), "log": state["conversation"].log}

    @api.post("/assistant")
    def send(body: Message):
        if not claude.available():
            raise HTTPException(503, f"The assistant needs a {claude.provider()} API key. Add it on the Settings page.")
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "Still working on your last request.")
        try:
            return agent.take_turn(state["conversation"], body.text, Toolbox(sessions))
        finally:
            busy.release()

    @api.delete("/assistant", status_code=204)
    def clear():
        state["conversation"] = agent.Conversation()

    @api.get("/approvals")
    def pending():
        with sessions() as session:
            query = select(Approval).where(Approval.status == "pending").order_by(Approval.id)
            return [columns(a) for a in session.scalars(query)]

    @api.post("/approvals/{approval_id}")
    def decide(approval_id: int, body: Decision):
        with sessions() as session:
            item = session.get(Approval, approval_id)
            if item is None or item.status != "pending":
                raise HTTPException(404, "not waiting any more")
            if item.kind == "question" and body.decision == "approve" and not body.answer.strip():
                raise HTTPException(400, "Type an answer first.")
            if item.kind == "delete_search" and body.decision == "approve":
                search = session.get(Search, item.data["search_id"])
                if search:
                    delete_search(session, search)
            item.status = "approved" if body.decision == "approve" else "rejected"
            item.answer = body.answer.strip()
            session.commit()
            return columns(item)

    return api
