"""Standalone AI operation endpoints (run a single agent, not the full pipeline)"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.database.models import Inventory, Order, Recommendation
from backend.llm.client import groq_client
from backend.routers.auth import get_current_user
from backend.services.agent_data_service import build_top_product_agent_input
from backend.workflows.langgraph_workflow import (
    DemandForecastAgent, InventoryOptimizationAgent, PricingOptimizationAgent,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ai", tags=["ai-ops"], dependencies=[Depends(get_current_user)])

demand_agent = DemandForecastAgent()
inventory_agent = InventoryOptimizationAgent()
pricing_agent = PricingOptimizationAgent()


class AssistantRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1_000)


def _get_agent_input(db: Session) -> dict:
    agent_input = build_top_product_agent_input(db)
    if not agent_input:
        raise HTTPException(status_code=400, detail="Insufficient sales data to run agent")
    return agent_input


@router.post("/forecast")
async def run_forecast(db: Session = Depends(get_db)):
    agent_input = _get_agent_input(db)
    return await run_in_threadpool(demand_agent.execute, agent_input)


@router.post("/optimize-inventory")
async def run_inventory_optimization(db: Session = Depends(get_db)):
    agent_input = _get_agent_input(db)
    return await run_in_threadpool(inventory_agent.execute, agent_input)


@router.post("/optimize-pricing")
async def run_pricing_optimization(db: Session = Depends(get_db)):
    agent_input = _get_agent_input(db)
    return await run_in_threadpool(pricing_agent.execute, agent_input)


def _fallback_assistant_answer(db: Session) -> str:
    orders = db.query(Order).all()
    inventory = db.query(Inventory).all()
    total_sales = sum(order.total_amount or 0 for order in orders)
    low_stock = [item for item in inventory if item.quantity_on_hand < item.reorder_point]
    agent_input = build_top_product_agent_input(db)

    if not orders:
        return "There are no orders yet. Add demo data or create an order to unlock sales and demand insights."

    top_product = agent_input["top_product_name"] if agent_input else "the current best-selling product"
    stock_note = (
        f"{len(low_stock)} item(s) are below their reorder point; review Inventory and reorder them."
        if low_stock else "No inventory items are currently below their reorder point."
    )
    return (
        f"Operations snapshot: {len(orders)} order(s) generated ${total_sales:,.2f} in sales. "
        f"{top_product} is the strongest product by units sold. {stock_note}"
    )


@router.post("/assistant")
async def ask_assistant(payload: AssistantRequest, db: Session = Depends(get_db)):
    """Answer an operational question with Groq when configured, otherwise use live rule-based insight."""
    fallback = _fallback_assistant_answer(db)
    try:
        answer = await run_in_threadpool(
            groq_client.complete_text,
            [
                {"role": "system", "content": "You are a concise e-commerce operations assistant. Give practical, data-grounded advice."},
                {"role": "user", "content": f"Question: {payload.question}\n\nLive operations context: {fallback}"},
            ],
        )
        source = "groq"
    except Exception as exc:
        logger.info("Assistant LLM call unavailable; returning local insight: %s", exc)
        answer = fallback
        source = "local"
    return {"answer": answer, "source": source}


@router.get("/performance")
async def ai_performance(db: Session = Depends(get_db)):
    recs = db.query(Recommendation).all()
    if not recs:
        return {"total": 0, "average_confidence": 0, "approved": 0, "rejected": 0, "pending": 0}

    return {
        "total": len(recs),
        "average_confidence": round(sum(r.confidence_score or 0 for r in recs) / len(recs), 2),
        "approved": len([r for r in recs if r.approval_status == "approved"]),
        "rejected": len([r for r in recs if r.approval_status == "rejected"]),
        "pending": len([r for r in recs if r.approval_status == "pending"]),
    }
