"""FastAPI entrypoint for Swiggy Flock — Multi-Campus Hostel Batching API.

Run locally with:
    uvicorn main:app --reload
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import batch_engine
import mcp_client


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Pre-warm in-memory campus catalogs on startup and clean up HTTP client on exit."""
    college_ids = [c["college_id"] for c in batch_engine.list_colleges()]
    await mcp_client.prewarm_catalog_cache(college_ids)
    try:
        yield
    finally:
        await mcp_client.close_http_client()


app = FastAPI(
    title="Swiggy Flock API",
    description="Docker-free FastAPI backend for Swiggy Flock powered by Food, Instamart & Dineout MCP.",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------

class StudentAuthRequest(BaseModel):
    name: str = Field(..., min_length=1, examples=["Aarav Sharma"])
    college_id: str = Field(..., min_length=1, examples=["rvce"])
    hostel: str = Field(..., min_length=1, examples=["Chamundi Block"])
    room_no: str = Field(default="", examples=["G-104"])
    phone: str = Field(default="", examples=["9876543210"])


class StudentProfileUpdateRequest(BaseModel):
    old_name: str = Field(..., min_length=1, examples=["Aisha Verma"])
    name: str = Field(..., min_length=1, examples=["Aisha K. Verma"])
    college_id: str = Field(..., min_length=1, examples=["rvce"])
    hostel: str = Field(..., min_length=1, examples=["Chamundi Block"])
    room_no: str = Field(default="", examples=["G-104"])
    phone: str = Field(default="", examples=["9876543210"])


class OpsAuthRequest(BaseModel):
    ops_id: str = Field(..., min_length=1, examples=["OPS-BLR-01"])
    pin: str = Field(..., min_length=1, examples=["1234"])


class OrderItemPayload(BaseModel):
    id: str | None = None
    name: str = Field(..., min_length=1, examples=["Hyderabadi Chicken Dum Biryani"])
    restaurant: str = Field(default="Swiggy Partner", min_length=1, examples=["Biryani Blues"])
    category: str = Field(default="Meals", examples=["Meals"])
    price_inr: int = Field(..., gt=0, examples=[219])
    qty: int = Field(default=1, ge=1, le=20, examples=[1])


class PlaceOrderRequest(BaseModel):
    student_name: str = Field(..., min_length=1, examples=["Aisha Verma"])
    hostel: str = Field(..., min_length=1, examples=["Chamundi Block"])
    window_id: str = Field(..., min_length=1, examples=["dinner-830"])
    items: list[OrderItemPayload] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Health & Auth Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "swiggy-flock-backend"}


@app.post("/api/auth/student")
async def auth_student(payload: StudentAuthRequest) -> dict[str, Any]:
    """Create a demo student session tied to a college & hostel block."""
    try:
        college = batch_engine.get_college_info(payload.college_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "authenticated": True,
        "role": "student",
        "session_token": f"stu-{uuid.uuid4().hex[:16]}",
        "student": {
            "name": payload.name.strip(),
            "college_id": college["college_id"],
            "college_name": college["name"],
            "college_short": college["short_name"],
            "city": college["city"],
            "hostel": payload.hostel.strip(),
            "room_no": payload.room_no.strip(),
            "phone": payload.phone.strip(),
        },
    }


@app.put("/api/auth/student/profile")
async def update_student_profile(payload: StudentProfileUpdateRequest) -> dict[str, Any]:
    """Update student profile details and propagate name changes to existing orders."""
    try:
        college = batch_engine.get_college_info(payload.college_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    cleaned_name = payload.name.strip()
    cleaned_hostel = payload.hostel.strip()
    if not cleaned_name or not cleaned_hostel:
        raise HTTPException(status_code=400, detail="Name and hostel block are required.")

    updated_orders = batch_engine.update_student_profile_records(
        old_name=payload.old_name,
        new_name=cleaned_name,
        college_id=college["college_id"],
        hostel=cleaned_hostel,
        room_no=payload.room_no,
        phone=payload.phone,
    )

    return {
        "updated": True,
        "updated_orders_count": updated_orders,
        "student": {
            "name": cleaned_name,
            "college_id": college["college_id"],
            "college_name": college["name"],
            "college_short": college["short_name"],
            "city": college["city"],
            "hostel": cleaned_hostel,
            "room_no": payload.room_no.strip(),
            "phone": payload.phone.strip(),
        },
    }


@app.post("/api/auth/ops")
async def auth_ops(payload: OpsAuthRequest) -> dict[str, Any]:
    """Demo Ops login accepting OPS-BLR-01 / 1234 or any non-empty credentials."""
    ops_id = payload.ops_id.strip().upper()
    pin = payload.pin.strip()
    if not ops_id or not pin:
        raise HTTPException(status_code=400, detail="Both ops_id and pin are required.")

    is_primary = ops_id == "OPS-BLR-01" and pin == "1234"
    return {
        "authenticated": True,
        "role": "ops",
        "session_token": f"ops-{uuid.uuid4().hex[:16]}",
        "ops_manager": {
            "ops_id": ops_id,
            "name": "Rohan Deshpande" if is_primary else f"Ops Manager ({ops_id})",
            "region": "South Campus Cluster" if is_primary else "National Campus Ops",
            "access_level": "Admin" if is_primary else "Demo",
        },
    }


# ---------------------------------------------------------------------------
# Core Campus & Ordering Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/colleges")
async def get_colleges() -> dict[str, Any]:
    """Return all 5 supported Indian colleges and their hostel blocks."""
    colleges = batch_engine.list_colleges()
    return {
        "colleges": colleges,
        "total": len(colleges),
        "solo_delivery_fee_inr": batch_engine.SOLO_DELIVERY_FEE_INR,
        "min_students_for_free_delivery": batch_engine.MIN_STUDENTS_FOR_FREE_DELIVERY,
    }


@app.get("/api/campus/{college_id}/windows")
async def get_campus_windows(college_id: str) -> dict[str, Any]:
    """Return active gate-drop windows and batch progress for a college."""
    try:
        return batch_engine.get_campus_windows(college_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/campus/{college_id}/catalog")
async def get_campus_catalog(
    college_id: str,
    q: str | None = Query(default=None, description="Search keyword for dish, restaurant, or snack"),
    category: str | None = Query(default=None, description="Filter by 'Meals' or 'Instamart'"),
    veg_only: bool = Query(default=False, description="Return only vegetarian items"),
    max_price: int | None = Query(default=None, ge=1, le=2000, description="Max price in INR"),
) -> dict[str, Any]:
    """Return Food + Instamart items (with Unsplash photography) and Dineout squad deals."""
    try:
        college = batch_engine.get_college_info(college_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    catalog = await mcp_client.fetch_campus_catalog(
        college_id,
        q=q,
        category=category,
        veg_only=veg_only,
        max_price=max_price,
    )
    return {
        "college": college,
        **catalog,
    }


@app.post("/api/campus/{college_id}/order")
async def place_campus_order(college_id: str, payload: PlaceOrderRequest) -> dict[str, Any]:
    """Update a drop window batch deterministically and return updated batch + order receipt."""
    try:
        result = batch_engine.place_order(
            college_id=college_id,
            student_name=payload.student_name,
            hostel=payload.hostel,
            window_id=payload.window_id,
            items=[item.model_dump() for item in payload.items],
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return result


# ---------------------------------------------------------------------------
# Order History, Cancellation & Live Tracking Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/orders")
async def list_orders(
    student_name: str | None = Query(default=None, description="Filter orders by student name"),
) -> dict[str, Any]:
    """Return placed orders newest-first, optionally filtered by student_name."""
    orders = batch_engine.get_orders(student_name=student_name)
    active_count = sum(1 for o in orders if o["status"] not in {"Cancelled", "Delivered"})
    return {
        "orders": orders,
        "total": len(orders),
        "active_count": active_count,
    }


@app.post("/api/orders/{order_id}/cancel")
async def cancel_order_endpoint(order_id: str) -> dict[str, Any]:
    """Cancel an order still in Batch Filling or Kitchen Preparing and recompute batch metrics."""
    try:
        return batch_engine.cancel_order(order_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/orders/{order_id}/advance")
async def advance_order_endpoint(order_id: str) -> dict[str, Any]:
    """Advance an active order to the next tracking status stage."""
    try:
        return batch_engine.advance_order(order_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Ops Overview Endpoint
# ---------------------------------------------------------------------------

@app.get("/api/ops/overview")
async def ops_overview() -> dict[str, Any]:
    """Return cross-campus & per-college unit economics, active batches, and recent orders."""
    return batch_engine.get_ops_overview()


# ---------------------------------------------------------------------------
# Static Frontend Serving (../frontend)
# ---------------------------------------------------------------------------

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    @app.get("/")
    async def root_status() -> dict[str, Any]:
        return {
            "service": "Swiggy Flock API",
            "version": "2.0.0",
            "docs_url": "/docs",
        }
