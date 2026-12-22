"""High-performance async Streamable HTTP MCP client for Swiggy Food, Instamart, and Dineout.

Performance architecture:
  - Single reusable `httpx.AsyncClient` with ultra-short timeouts (0.4s total, 0.2s connect).
  - Fail-fast circuit breaker (`300s` cooldown on any live failure/timeout/auth error).
  - Per-college in-memory TTL cache (`600s`) pre-warmed at FastAPI startup.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Any

import httpx

FOOD_MCP_ENDPOINT = "https://mcp.swiggy.com/food"
IM_MCP_ENDPOINT = "https://mcp.swiggy.com/im"
DINEOUT_MCP_ENDPOINT = "https://mcp.swiggy.com/dineout"

CACHE_TTL_SECONDS = 600.0
MCP_COOLDOWN_SECONDS = 300.0
HTTP_TIMEOUT = httpx.Timeout(
    float(os.getenv("SWIGGY_MCP_TIMEOUT", "0.4")),
    connect=0.2,
)
SWIGGY_MCP_AUTH_TOKEN = os.getenv("SWIGGY_MCP_AUTH_TOKEN", "").strip()
FORCE_SIMULATED_MCP = os.getenv("SWIGGY_MCP_FORCE_SIMULATED", "").lower() in {
    "1",
    "true",
    "yes",
}

# Reusable client + circuit breaker + TTL cache
_http_client: httpx.AsyncClient | None = None
_mcp_cooldown_until: float = 0.0
_CATALOG_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _get_http_client() -> httpx.AsyncClient:
    """Return the single shared AsyncClient instance."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            timeout=HTTP_TIMEOUT,
            limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "User-Agent": "swiggy-flock-backend/2.1",
            },
        )
    return _http_client


async def close_http_client() -> None:
    """Close the shared AsyncClient cleanly on shutdown."""
    global _http_client
    if _http_client is not None and not _http_client.is_closed:
        await _http_client.aclose()
    _http_client = None


def _trip_circuit_breaker() -> None:
    global _mcp_cooldown_until
    _mcp_cooldown_until = time.time() + MCP_COOLDOWN_SECONDS


def _is_circuit_open() -> bool:
    return time.time() < _mcp_cooldown_until


# ---------------------------------------------------------------------------
# Verified High-Res Unsplash Photography URLs (HTTP 200 checked)
# ---------------------------------------------------------------------------

IMG = {
    "biryani": "https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=800&q=80",
    "biryani_veg": "https://images.unsplash.com/photo-1589302168068-964664d93dc0?auto=format&fit=crop&w=800&q=80",
    "dosa": "https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=800&q=80",
    "dosa_ghee": "https://images.unsplash.com/photo-1630383249896-424e482df921?auto=format&fit=crop&w=800&q=80",
    "paneer": "https://images.unsplash.com/photo-1565557623262-b51c2513a641?auto=format&fit=crop&w=800&q=80",
    "wrap": "https://images.unsplash.com/photo-1626700051175-6818013e1d4f?auto=format&fit=crop&w=800&q=80",
    "burger": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=800&q=80",
    "pizza": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=800&q=80",
    "noodles": "https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=800&q=80",
    "momos": "https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=800&q=80",
    "coffee": "https://images.unsplash.com/photo-1461023058943-07fcbe16d735?auto=format&fit=crop&w=800&q=80",
    "fries": "https://images.unsplash.com/photo-1573080496219-bb080dd4f877?auto=format&fit=crop&w=800&q=80",
    "chips": "https://images.unsplash.com/photo-1566478989037-eec170784d0b?auto=format&fit=crop&w=800&q=80",
    "cookies": "https://images.unsplash.com/photo-1499636136210-6f4ee915583e?auto=format&fit=crop&w=800&q=80",
    "soda": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=800&q=80",
    "energy": "https://images.unsplash.com/photo-1527960471264-932f39eb5846?auto=format&fit=crop&w=800&q=80",
    "icecream": "https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=800&q=80",
    "pasta": "https://images.unsplash.com/photo-1621996346565-e3dbc646d9a9?auto=format&fit=crop&w=800&q=80",
    "sandwich": "https://images.unsplash.com/photo-1528735602780-2552fd46c7af?auto=format&fit=crop&w=800&q=80",
    "ramen": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=800&q=80",
    "chai": "https://images.unsplash.com/photo-1571934811356-5cc061b6821f?auto=format&fit=crop&w=800&q=80",
    "dine_1": "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=800&q=80",
    "dine_2": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=800&q=80",
    "dine_3": "https://images.unsplash.com/photo-1552566626-52f8b828add9?auto=format&fit=crop&w=800&q=80",
    "dine_4": "https://images.unsplash.com/photo-1559339352-11d035aa65de?auto=format&fit=crop&w=800&q=80",
}


# ---------------------------------------------------------------------------
# Curated Indian Campus Fallback Catalog (prices strictly ₹60 – ₹220)
# ---------------------------------------------------------------------------

CAMPUS_MEALS_CATALOG: list[dict[str, Any]] = [
    {
        "id": "meal-01",
        "name": "Hyderabadi Chicken Dum Biryani",
        "restaurant": "Biryani Blues",
        "category": "Meals",
        "is_veg": False,
        "price_inr": 219,
        "rating": 4.6,
        "prep_mins": 22,
        "tag": "Bestseller",
        "image_url": IMG["biryani"],
    },
    {
        "id": "meal-02",
        "name": "Subz Dum Veg Biryani",
        "restaurant": "Behrouz Express",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 189,
        "rating": 4.5,
        "prep_mins": 20,
        "tag": "Student Fav",
        "image_url": IMG["biryani_veg"],
    },
    {
        "id": "meal-03",
        "name": "Crisp Masala Dosa + Chutney",
        "restaurant": "Udupi Upahar",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 99,
        "rating": 4.7,
        "prep_mins": 12,
        "tag": "Pocket Friendly",
        "image_url": IMG["dosa"],
    },
    {
        "id": "meal-04",
        "name": "Ghee Roast Podi Dosa",
        "restaurant": "MTR Campus Kitchen",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 125,
        "rating": 4.6,
        "prep_mins": 14,
        "tag": "Bestseller",
        "image_url": IMG["dosa_ghee"],
    },
    {
        "id": "meal-05",
        "name": "Smoky Paneer Tikka Wrap",
        "restaurant": "Faasos",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 159,
        "rating": 4.3,
        "prep_mins": 15,
        "tag": "Student Fav",
        "image_url": IMG["wrap"],
    },
    {
        "id": "meal-06",
        "name": "Paneer Butter Masala Bowl",
        "restaurant": "EatFit Hostel Bowls",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 199,
        "rating": 4.4,
        "prep_mins": 18,
        "tag": "Protein Pick",
        "image_url": IMG["paneer"],
    },
    {
        "id": "meal-07",
        "name": "Crispy Chicken Fillet Burger",
        "restaurant": "Leon's Burgers & Wings",
        "category": "Meals",
        "is_veg": False,
        "price_inr": 169,
        "rating": 4.4,
        "prep_mins": 16,
        "tag": "Late-Night Hit",
        "image_url": IMG["burger"],
    },
    {
        "id": "meal-08",
        "name": "Personal Margherita Cheese Pizza",
        "restaurant": "Oven Story Pizza",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 209,
        "rating": 4.3,
        "prep_mins": 21,
        "tag": "Bestseller",
        "image_url": IMG["pizza"],
    },
    {
        "id": "meal-09",
        "name": "Smoky Veg Hakka Noodles",
        "restaurant": "Chinese Wok",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 165,
        "rating": 4.3,
        "prep_mins": 17,
        "tag": "Student Fav",
        "image_url": IMG["noodles"],
    },
    {
        "id": "meal-10",
        "name": "Steamed Chicken Darjeeling Momos",
        "restaurant": "Wow! Momo",
        "category": "Meals",
        "is_veg": False,
        "price_inr": 149,
        "rating": 4.4,
        "prep_mins": 14,
        "tag": "Spicy Pick",
        "image_url": IMG["momos"],
    },
    {
        "id": "meal-11",
        "name": "Creamy Arrabbiata Penne Pasta",
        "restaurant": "The Pasta Bowl Co.",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 195,
        "rating": 4.2,
        "prep_mins": 19,
        "tag": "Chef's Pick",
        "image_url": IMG["pasta"],
    },
    {
        "id": "meal-12",
        "name": "Bombay Grilled Cheese Sandwich",
        "restaurant": "Chai Point",
        "category": "Meals",
        "is_veg": True,
        "price_inr": 119,
        "rating": 4.3,
        "prep_mins": 12,
        "tag": "Quick Bite",
        "image_url": IMG["sandwich"],
    },
]

CAMPUS_INSTAMART_CATALOG: list[dict[str, Any]] = [
    {
        "id": "im-01",
        "name": "Masala Ramen Noodles Twin Pack",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 75,
        "rating": 4.8,
        "prep_mins": 9,
        "tag": "Study Fuel",
        "image_url": IMG["ramen"],
    },
    {
        "id": "im-02",
        "name": "Iced Cold Coffee Bottle (2-Pack)",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 80,
        "rating": 4.6,
        "prep_mins": 8,
        "tag": "Student Fav",
        "image_url": IMG["coffee"],
    },
    {
        "id": "im-03",
        "name": "Chilled Energy Drink Can (250ml)",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 125,
        "rating": 4.7,
        "prep_mins": 8,
        "tag": "All-Nighter",
        "image_url": IMG["energy"],
    },
    {
        "id": "im-04",
        "name": "Peri-Peri Crispy Fries Combo",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 110,
        "rating": 4.4,
        "prep_mins": 10,
        "tag": "Late-Night Hit",
        "image_url": IMG["fries"],
    },
    {
        "id": "im-05",
        "name": "Masala Potato Chips Party Pack",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 60,
        "rating": 4.7,
        "prep_mins": 7,
        "tag": "Pocket Friendly",
        "image_url": IMG["chips"],
    },
    {
        "id": "im-06",
        "name": "Choco-Chunk Cookies Box",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 90,
        "rating": 4.6,
        "prep_mins": 8,
        "tag": "Sweet Craving",
        "image_url": IMG["cookies"],
    },
    {
        "id": "im-07",
        "name": "Cola Zero Share Pack (2 Cans)",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 80,
        "rating": 4.5,
        "prep_mins": 7,
        "tag": "Bestseller",
        "image_url": IMG["soda"],
    },
    {
        "id": "im-08",
        "name": "Belgian Chocolate Sundae Tub",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 145,
        "rating": 4.8,
        "prep_mins": 9,
        "tag": "Wing Treat",
        "image_url": IMG["icecream"],
    },
    {
        "id": "im-09",
        "name": "Instant Masala Chai Flask Kit",
        "restaurant": "Swiggy Instamart",
        "category": "Instamart",
        "is_veg": True,
        "price_inr": 95,
        "rating": 4.5,
        "prep_mins": 8,
        "tag": "Study Fuel",
        "image_url": IMG["chai"],
    },
]

COLLEGE_DINEOUT_DEALS: dict[str, list[dict[str, Any]]] = {
    "nitk": [
        {
            "id": "do-nitk-1",
            "restaurant": "Ocean Pearl Coastal Kitchen",
            "discount": "Flat 25% off for 4+ students",
            "distance": "1.2 km from Main Gate",
            "cuisine": "Mangalorean • Seafood",
            "rating": 4.6,
            "min_group_size": 4,
            "image_url": IMG["dine_1"],
        },
        {
            "id": "do-nitk-2",
            "restaurant": "Surathkal Spice Route",
            "discount": "Flat 20% off + Free Mocktail",
            "distance": "0.9 km from Mega Tower",
            "cuisine": "North Indian • Tandoor",
            "rating": 4.4,
            "min_group_size": 4,
            "image_url": IMG["dine_2"],
        },
        {
            "id": "do-nitk-3",
            "restaurant": "Beachside Brew Cafe",
            "discount": "Buy 2 Get 1 on Squad Pizzas",
            "distance": "1.5 km from Beach Road",
            "cuisine": "Cafe • Wood-Fired Pizza",
            "rating": 4.5,
            "min_group_size": 3,
            "image_url": IMG["dine_3"],
        },
    ],
    "rvce": [
        {
            "id": "do-rvce-1",
            "restaurant": "Pattangere Tandoor House",
            "discount": "Flat 25% off for 4+ students",
            "distance": "0.7 km from Main Gate",
            "cuisine": "North Indian • Biryani",
            "rating": 4.5,
            "min_group_size": 4,
            "image_url": IMG["dine_1"],
        },
        {
            "id": "do-rvce-2",
            "restaurant": "RR Nagar Brew & Grill",
            "discount": "Flat 30% off on Weeknights",
            "distance": "1.6 km from Cauvery Block",
            "cuisine": "Continental • Burgers",
            "rating": 4.6,
            "min_group_size": 4,
            "image_url": IMG["dine_4"],
        },
        {
            "id": "do-rvce-3",
            "restaurant": "South Junction Kitchen",
            "discount": "Flat 20% off on Thali Combos",
            "distance": "1.1 km from Metro Gate",
            "cuisine": "South Indian • Filter Kaapi",
            "rating": 4.4,
            "min_group_size": 3,
            "image_url": IMG["dine_2"],
        },
        {
            "id": "do-rvce-4",
            "restaurant": "Wok & Flame Bistro",
            "discount": "Free Starter for Squad of 5+",
            "distance": "1.8 km from Mysuru Road",
            "cuisine": "Pan-Asian • Dim Sum",
            "rating": 4.3,
            "min_group_size": 5,
            "image_url": IMG["dine_3"],
        },
    ],
    "vit": [
        {
            "id": "do-vit-1",
            "restaurant": "Katpadi Courtyard Grill",
            "discount": "Flat 25% off for 4+ students",
            "distance": "0.8 km from Gate 1",
            "cuisine": "BBQ • Indian Grills",
            "rating": 4.5,
            "min_group_size": 4,
            "image_url": IMG["dine_4"],
        },
        {
            "id": "do-vit-2",
            "restaurant": "Zaitoon Express Lounge",
            "discount": "Flat 20% off on Mandi Platters",
            "distance": "1.3 km from Main Gate",
            "cuisine": "Arabian • Biryani",
            "rating": 4.6,
            "min_group_size": 4,
            "image_url": IMG["dine_1"],
        },
        {
            "id": "do-vit-3",
            "restaurant": "Vellore Roast Cafe",
            "discount": "25% off on Coffee & Waffles",
            "distance": "1.0 km from SJT Gate",
            "cuisine": "Cafe • Desserts",
            "rating": 4.4,
            "min_group_size": 3,
            "image_url": IMG["dine_2"],
        },
    ],
    "psg": [
        {
            "id": "do-psg-1",
            "restaurant": "Peelamedu Spice Table",
            "discount": "Flat 25% off for 4+ students",
            "distance": "0.6 km from Avinashi Gate",
            "cuisine": "Kongu • Chettinad",
            "rating": 4.6,
            "min_group_size": 4,
            "image_url": IMG["dine_2"],
        },
        {
            "id": "do-psg-2",
            "restaurant": "Kovai Cloud Bistro",
            "discount": "Flat 20% off + Free Garlic Bread",
            "distance": "1.4 km from Tech Park",
            "cuisine": "Italian • Cafe",
            "rating": 4.4,
            "min_group_size": 4,
            "image_url": IMG["dine_3"],
        },
        {
            "id": "do-psg-3",
            "restaurant": "Hope College Wok Bar",
            "discount": "Flat 30% off Late Lunch",
            "distance": "1.1 km from Campus",
            "cuisine": "Chinese • Noodles",
            "rating": 4.3,
            "min_group_size": 4,
            "image_url": IMG["dine_4"],
        },
    ],
    "iitm": [
        {
            "id": "do-iitm-1",
            "restaurant": "Adyar Ananda Courtyard",
            "discount": "Flat 20% off for 4+ students",
            "distance": "1.5 km from Main Gate",
            "cuisine": "South Indian • Sweets",
            "rating": 4.7,
            "min_group_size": 4,
            "image_url": IMG["dine_1"],
        },
        {
            "id": "do-iitm-2",
            "restaurant": "Velachery Grill Republic",
            "discount": "Flat 25% off on Squad Buffets",
            "distance": "1.9 km from Taramani Gate",
            "cuisine": "North Indian • BBQ",
            "rating": 4.5,
            "min_group_size": 4,
            "image_url": IMG["dine_4"],
        },
        {
            "id": "do-iitm-3",
            "restaurant": "Guindy Brew House",
            "discount": "25% off + Free Fries on ₹800+",
            "distance": "1.7 km from Main Gate",
            "cuisine": "Cafe • Burgers",
            "rating": 4.4,
            "min_group_size": 3,
            "image_url": IMG["dine_3"],
        },
        {
            "id": "do-iitm-4",
            "restaurant": "Madras Noodle Co.",
            "discount": "Flat 20% off for Study Groups",
            "distance": "1.2 km from Adyar Gate",
            "cuisine": "Asian • Ramen & Bowls",
            "rating": 4.5,
            "min_group_size": 4,
            "image_url": IMG["dine_2"],
        },
    ],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _build_trace(
    *,
    tool_name: str,
    endpoint: str,
    latency_ms: float,
    mode: str,
    query: str,
    result_count: int,
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    trace: dict[str, Any] = {
        "tool_name": tool_name,
        "endpoint": endpoint,
        "latency_ms": round(latency_ms, 2),
        "mode": mode,
        "query": query,
        "result_count": result_count,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if fallback_reason:
        trace["fallback_reason"] = fallback_reason
    return trace


def _parse_mcp_response(response: httpx.Response) -> dict[str, Any] | None:
    content_type = response.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        data = response.json()
        return data if isinstance(data, dict) else None
    if "text/event-stream" in content_type:
        for line in response.text.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                if not raw or raw == "[DONE]":
                    continue
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue
    return None


async def _call_live_mcp(
    endpoint: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Fail-fast JSON-RPC 2.0 Streamable HTTP MCP call using the shared AsyncClient."""
    if FORCE_SIMULATED_MCP:
        return None, "forced_simulated_mode"
    if _is_circuit_open():
        return None, "circuit_breaker_open"

    extra_headers: dict[str, str] = {}
    if SWIGGY_MCP_AUTH_TOKEN:
        extra_headers["Authorization"] = f"Bearer {SWIGGY_MCP_AUTH_TOKEN}"

    rpc_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments},
    }

    try:
        client = _get_http_client()
        resp = await client.post(endpoint, headers=extra_headers or None, json=rpc_body)
        if resp.status_code in (401, 403):
            _trip_circuit_breaker()
            return None, f"auth_required_http_{resp.status_code}"
        if resp.status_code >= 400:
            _trip_circuit_breaker()
            return None, f"http_error_{resp.status_code}"

        parsed = _parse_mcp_response(resp)
        if not parsed or "error" in parsed:
            _trip_circuit_breaker()
            return None, "invalid_or_error_mcp_payload"

        result = parsed.get("result")
        if not isinstance(result, dict):
            _trip_circuit_breaker()
            return None, "empty_mcp_result"

        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            for key in ("items", "deals", "restaurants", "products", "results"):
                val = structured.get(key)
                if isinstance(val, list) and val:
                    return val, None

        _trip_circuit_breaker()
        return None, "unstructured_live_payload"
    except httpx.TimeoutException:
        _trip_circuit_breaker()
        return None, "timeout"
    except httpx.RequestError as exc:
        _trip_circuit_breaker()
        return None, f"network_error:{exc.__class__.__name__}"


def _filter_items(
    items: list[dict[str, Any]],
    *,
    q: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
) -> list[dict[str, Any]]:
    tokens = _tokenize(q or "")
    filtered: list[dict[str, Any]] = []

    for item in items:
        if veg_only and not item.get("is_veg", False):
            continue
        if max_price is not None and int(item["price_inr"]) > max_price:
            continue
        if tokens:
            haystack = " ".join(
                [
                    str(item.get("name", "")),
                    str(item.get("restaurant", "")),
                    str(item.get("category", "")),
                    str(item.get("tag", "")),
                    "veg" if item.get("is_veg") else "nonveg non-veg chicken",
                ]
            ).lower()
            if not any(tok in haystack for tok in tokens):
                continue
        filtered.append(item)

    return filtered


def _apply_catalog_filters(
    base_catalog: dict[str, Any],
    *,
    q: str | None = None,
    category: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    cache_hit: bool = False,
) -> dict[str, Any]:
    """Slice a cached unfiltered campus catalog instantaneously in memory."""
    cat_norm = (category or "").strip().lower()
    meals = _filter_items(base_catalog["meals"], q=q, veg_only=veg_only, max_price=max_price)
    instamart = _filter_items(base_catalog["instamart"], q=q, veg_only=veg_only, max_price=max_price)

    if cat_norm == "meals":
        items = meals
    elif cat_norm == "instamart":
        items = instamart
    else:
        items = [*meals, *instamart]

    deals = base_catalog["dineout_deals"]
    tokens = _tokenize(q or "")
    if tokens:
        matched_deals = [
            d
            for d in deals
            if any(
                tok in f"{d.get('restaurant', '')} {d.get('cuisine', '')} {d.get('discount', '')}".lower()
                for tok in tokens
            )
        ]
        filtered_deals = matched_deals if matched_deals else deals
    else:
        filtered_deals = deals

    return {
        "college_id": base_catalog["college_id"],
        "items": items,
        "meals": meals,
        "instamart": instamart,
        "dineout_deals": filtered_deals,
        "counts": {
            "total_items": len(items),
            "meals": len(meals),
            "instamart": len(instamart),
            "dineout_deals": len(filtered_deals),
        },
        "mcp_trace": {
            **base_catalog["mcp_trace"],
            "cache_hit": cache_hit,
        },
    }


# ---------------------------------------------------------------------------
# Public Async MCP Functions
# ---------------------------------------------------------------------------

async def _fetch_single_source(
    *,
    endpoint: str,
    tool_name: str,
    arguments: dict[str, Any],
    fallback_data: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    started = time.perf_counter()
    live_data, reason = await _call_live_mcp(endpoint, tool_name, arguments)
    if live_data is not None:
        data = live_data
        mode = "live_mcp"
    else:
        data = fallback_data
        mode = "simulated_mcp"

    latency_ms = (time.perf_counter() - started) * 1000.0
    trace = _build_trace(
        tool_name=tool_name,
        endpoint=endpoint,
        latency_ms=latency_ms,
        mode=mode,
        query="all",
        result_count=len(data),
        fallback_reason=reason,
    )
    return data, trace


async def _load_full_catalog_into_cache(college_id: str) -> dict[str, Any]:
    """Fetch Food, Instamart, and Dineout concurrently on a cache miss and store for 600s."""
    raw_results = await asyncio.gather(
        _fetch_single_source(
            endpoint=FOOD_MCP_ENDPOINT,
            tool_name="search_campus_meals",
            arguments={"college_id": college_id},
            fallback_data=CAMPUS_MEALS_CATALOG,
        ),
        _fetch_single_source(
            endpoint=IM_MCP_ENDPOINT,
            tool_name="search_instamart_addons",
            arguments={"college_id": college_id},
            fallback_data=CAMPUS_INSTAMART_CATALOG,
        ),
        _fetch_single_source(
            endpoint=DINEOUT_MCP_ENDPOINT,
            tool_name="get_dineout_group_deals",
            arguments={"college_id": college_id},
            fallback_data=COLLEGE_DINEOUT_DEALS.get(college_id, COLLEGE_DINEOUT_DEALS["iitm"]),
        ),
        return_exceptions=True,
    )

    fallback_specs = [
        (CAMPUS_MEALS_CATALOG, FOOD_MCP_ENDPOINT, "search_campus_meals"),
        (CAMPUS_INSTAMART_CATALOG, IM_MCP_ENDPOINT, "search_instamart_addons"),
        (COLLEGE_DINEOUT_DEALS.get(college_id, COLLEGE_DINEOUT_DEALS["iitm"]), DINEOUT_MCP_ENDPOINT, "get_dineout_group_deals"),
    ]

    datasets: list[list[dict[str, Any]]] = []
    traces: list[dict[str, Any]] = []

    for res, (fb_data, endpoint, tool_name) in zip(raw_results, fallback_specs):
        if isinstance(res, BaseException):
            _trip_circuit_breaker()
            datasets.append(fb_data)
            traces.append(
                _build_trace(
                    tool_name=tool_name,
                    endpoint=endpoint,
                    latency_ms=0.1,
                    mode="simulated_mcp",
                    query="all",
                    result_count=len(fb_data),
                    fallback_reason=f"exception:{res.__class__.__name__}",
                )
            )
        else:
            data, trace = res
            datasets.append(data)
            traces.append(trace)

    meals, instamart, deals = datasets
    all_live = all(t["mode"] == "live_mcp" for t in traces)
    any_live = any(t["mode"] == "live_mcp" for t in traces)
    combined_mode = "live_mcp" if all_live else ("hybrid_mcp" if any_live else "simulated_mcp")

    full_catalog = {
        "college_id": college_id,
        "meals": meals,
        "instamart": instamart,
        "dineout_deals": deals,
        "mcp_trace": {
            "mode": combined_mode,
            "latency_ms": round(max(t["latency_ms"] for t in traces), 2),
            "endpoints": [FOOD_MCP_ENDPOINT, IM_MCP_ENDPOINT, DINEOUT_MCP_ENDPOINT],
            "traces": traces,
            "cache_hit": False,
        },
    }

    _CATALOG_CACHE[college_id] = (time.time() + CACHE_TTL_SECONDS, full_catalog)
    return full_catalog


async def prewarm_catalog_cache(college_ids: list[str]) -> None:
    """Pre-populate the in-memory catalog cache for all colleges on FastAPI startup."""
    for cid in college_ids:
        await _load_full_catalog_into_cache(cid)


async def fetch_campus_catalog(
    college_id: str,
    *,
    q: str | None = None,
    category: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
) -> dict[str, Any]:
    """Return campus catalog from TTL cache (<1ms) or concurrent MCP fetch on miss."""
    now = time.time()
    cached = _CATALOG_CACHE.get(college_id)
    if cached is not None:
        expires_at, base_catalog = cached
        if now < expires_at:
            return _apply_catalog_filters(
                base_catalog,
                q=q,
                category=category,
                veg_only=veg_only,
                max_price=max_price,
                cache_hit=True,
            )

    base_catalog = await _load_full_catalog_into_cache(college_id)
    return _apply_catalog_filters(
        base_catalog,
        q=q,
        category=category,
        veg_only=veg_only,
        max_price=max_price,
        cache_hit=False,
    )
