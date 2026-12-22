"""Deterministic multi-campus batching and unit-economics engine for Swiggy Flock.

Supports 5 Indian colleges, each with 3 scheduled hostel gate-drop windows.
All delivery fees, batch unlocks, rider savings, and GMV metrics are computed
strictly deterministically in Python.
"""

from __future__ import annotations

import math
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

SOLO_DELIVERY_FEE_INR = 48
MIN_STUDENTS_FOR_FREE_DELIVERY = 4
MAX_ORDERS_PER_RIDER = 6

ORDER_STATUS_FLOW = [
    "Batch Filling",
    "Kitchen Preparing",
    "Rider En Route",
    "At Hostel Gate",
    "Delivered",
]
CANCELLABLE_STATUSES = {"Batch Filling", "Kitchen Preparing"}

_LOCK = threading.RLock()
_NEXT_ORDER_NUMBER = 4821


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seed_entry(
    student_name: str,
    hostel: str,
    item_name: str,
    restaurant: str,
    price_inr: int,
    category: str = "Meals",
    joined_at: str = "2026-12-22T14:20:00+00:00",
) -> dict[str, Any]:
    return {
        "order_id": f"ord-seed-{uuid.uuid4().hex[:6]}",
        "student_name": student_name,
        "hostel": hostel,
        "items": [
            {
                "name": item_name,
                "restaurant": restaurant,
                "price_inr": int(price_inr),
                "qty": 1,
                "category": category,
            }
        ],
        "subtotal_inr": int(price_inr),
        "item_summary": item_name,
        "restaurants": [restaurant],
        "joined_at": joined_at,
    }


def _make_windows(seeds: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    return {
        "dinner-830": {
            "window_id": "dinner-830",
            "title": "8:30 PM Dinner Drop",
            "slot_label": "8:30 PM",
            "closes_in_mins": 18,
            "min_students": MIN_STUDENTS_FOR_FREE_DELIVERY,
            "joined_students": seeds["dinner-830"],
        },
        "late-1030": {
            "window_id": "late-1030",
            "title": "10:30 PM Late-Night Drop",
            "slot_label": "10:30 PM",
            "closes_in_mins": 45,
            "min_students": MIN_STUDENTS_FOR_FREE_DELIVERY,
            "joined_students": seeds["late-1030"],
        },
        "study-1230": {
            "window_id": "study-1230",
            "title": "12:30 AM Study Drop",
            "slot_label": "12:30 AM",
            "closes_in_mins": 90,
            "min_students": MIN_STUDENTS_FOR_FREE_DELIVERY,
            "joined_students": seeds["study-1230"],
        },
    }


def _create_initial_colleges() -> dict[str, dict[str, Any]]:
    return {
        "nitk": {
            "college_id": "nitk",
            "name": "NITK Surathkal",
            "short_name": "NITK",
            "city": "Surathkal",
            "hostels": ["Mega Tower 1", "Block A", "Girls Hostel 2"],
            "windows": _make_windows(
                {
                    "dinner-830": [
                        _seed_entry("Rohan Pai", "Mega Tower 1", "Hyderabadi Chicken Dum Biryani", "Biryani Blues", 219, "Meals", "2026-12-22T14:05:00+00:00"),
                        _seed_entry("Neha Shetty", "Girls Hostel 2", "Crisp Masala Dosa + Chutney", "Udupi Upahar", 99, "Meals", "2026-12-22T14:12:00+00:00"),
                        _seed_entry("Karthik Rao", "Block A", "Smoky Paneer Tikka Wrap", "Faasos", 159, "Meals", "2026-12-22T14:18:00+00:00"),
                    ],
                    "late-1030": [
                        _seed_entry("Meghana Bhat", "Girls Hostel 2", "Steamed Chicken Darjeeling Momos", "Wow! Momo", 149, "Meals", "2026-12-22T14:32:00+00:00"),
                        _seed_entry("Siddharth Hegde", "Mega Tower 1", "Smoky Veg Hakka Noodles", "Chinese Wok", 165, "Meals", "2026-12-22T14:40:00+00:00"),
                    ],
                    "study-1230": [
                        _seed_entry("Aditi Kulkarni", "Girls Hostel 2", "Iced Cold Coffee Bottle (2-Pack)", "Swiggy Instamart", 80, "Instamart", "2026-12-22T15:02:00+00:00"),
                        _seed_entry("Pranav Shenoy", "Block A", "Masala Ramen Noodles Twin Pack", "Swiggy Instamart", 75, "Instamart", "2026-12-22T15:11:00+00:00"),
                    ],
                }
            ),
        },
        "rvce": {
            "college_id": "rvce",
            "name": "RV College of Engineering, Bengaluru",
            "short_name": "RVCE",
            "city": "Bengaluru",
            "hostels": ["Chamundi Block", "Cauvery Block", "DJ Hostel"],
            "windows": _make_windows(
                {
                    "dinner-830": [
                        _seed_entry("Aarav Sharma", "Chamundi Block", "Hyderabadi Chicken Dum Biryani", "Biryani Blues", 219, "Meals", "2026-12-22T14:04:00+00:00"),
                        _seed_entry("Ananya Gowda", "DJ Hostel", "Personal Margherita Cheese Pizza", "Oven Story Pizza", 209, "Meals", "2026-12-22T14:09:00+00:00"),
                        _seed_entry("Varun Nair", "Cauvery Block", "Paneer Butter Masala Bowl", "EatFit Hostel Bowls", 199, "Meals", "2026-12-22T14:16:00+00:00"),
                    ],
                    "late-1030": [
                        _seed_entry("Divya Menon", "DJ Hostel", "Crispy Chicken Fillet Burger", "Leon's Burgers & Wings", 169, "Meals", "2026-12-22T14:35:00+00:00"),
                        _seed_entry("Harshith K.", "Cauvery Block", "Creamy Arrabbiata Penne Pasta", "The Pasta Bowl Co.", 195, "Meals", "2026-12-22T14:44:00+00:00"),
                        _seed_entry("Shreya Joshi", "Chamundi Block", "Smoky Veg Hakka Noodles", "Chinese Wok", 165, "Meals", "2026-12-22T14:49:00+00:00"),
                    ],
                    "study-1230": [
                        _seed_entry("Nikhil Reddy", "Chamundi Block", "Chilled Energy Drink Can (250ml)", "Swiggy Instamart", 125, "Instamart", "2026-12-22T15:08:00+00:00"),
                        _seed_entry("Kavya Iyer", "DJ Hostel", "Instant Masala Chai Flask Kit", "Swiggy Instamart", 95, "Instamart", "2026-12-22T15:15:00+00:00"),
                    ],
                }
            ),
        },
        "vit": {
            "college_id": "vit",
            "name": "VIT Vellore",
            "short_name": "VIT",
            "city": "Vellore",
            "hostels": ["Q Block", "M Block", "Girls LH-B"],
            "windows": _make_windows(
                {
                    "dinner-830": [
                        _seed_entry("Arjun Malhotra", "Q Block", "Subz Dum Veg Biryani", "Behrouz Express", 189, "Meals", "2026-12-22T14:07:00+00:00"),
                        _seed_entry("Tanvi Verma", "Girls LH-B", "Smoky Paneer Tikka Wrap", "Faasos", 159, "Meals", "2026-12-22T14:15:00+00:00"),
                        _seed_entry("Rohit Sinha", "M Block", "Hyderabadi Chicken Dum Biryani", "Biryani Blues", 219, "Meals", "2026-12-22T14:21:00+00:00"),
                        _seed_entry("Ishita Banerjee", "Girls LH-B", "Crisp Masala Dosa + Chutney", "Udupi Upahar", 99, "Meals", "2026-12-22T14:25:00+00:00"),
                    ],
                    "late-1030": [
                        _seed_entry("Kunal Kapoor", "M Block", "Crispy Chicken Fillet Burger", "Leon's Burgers & Wings", 169, "Meals", "2026-12-22T14:38:00+00:00"),
                        _seed_entry("Riya Saxena", "Girls LH-B", "Steamed Chicken Darjeeling Momos", "Wow! Momo", 149, "Meals", "2026-12-22T14:47:00+00:00"),
                    ],
                    "study-1230": [
                        _seed_entry("Aman Gupta", "Q Block", "Peri-Peri Crispy Fries Combo", "Swiggy Instamart", 110, "Instamart", "2026-12-22T15:04:00+00:00"),
                        _seed_entry("Sneha Das", "Girls LH-B", "Belgian Chocolate Sundae Tub", "Swiggy Instamart", 145, "Instamart", "2026-12-22T15:19:00+00:00"),
                    ],
                }
            ),
        },
        "psg": {
            "college_id": "psg",
            "name": "PSG Tech, Coimbatore",
            "short_name": "PSG Tech",
            "city": "Coimbatore",
            "hostels": ["A Block", "G Block", "Ladies Hostel"],
            "windows": _make_windows(
                {
                    "dinner-830": [
                        _seed_entry("Vignesh S.", "A Block", "Ghee Roast Podi Dosa", "MTR Campus Kitchen", 125, "Meals", "2026-12-22T14:06:00+00:00"),
                        _seed_entry("Priyadharshini M.", "Ladies Hostel", "Paneer Butter Masala Bowl", "EatFit Hostel Bowls", 199, "Meals", "2026-12-22T14:14:00+00:00"),
                        _seed_entry("Surya Prakash", "G Block", "Subz Dum Veg Biryani", "Behrouz Express", 189, "Meals", "2026-12-22T14:22:00+00:00"),
                    ],
                    "late-1030": [
                        _seed_entry("Keerthana R.", "Ladies Hostel", "Bombay Grilled Cheese Sandwich", "Chai Point", 119, "Meals", "2026-12-22T14:33:00+00:00"),
                        _seed_entry("Deepak Raj", "G Block", "Smoky Veg Hakka Noodles", "Chinese Wok", 165, "Meals", "2026-12-22T14:46:00+00:00"),
                    ],
                    "study-1230": [
                        _seed_entry("Nandini B.", "Ladies Hostel", "Iced Cold Coffee Bottle (2-Pack)", "Swiggy Instamart", 80, "Instamart", "2026-12-22T15:01:00+00:00"),
                        _seed_entry("Aravind K.", "A Block", "Choco-Chunk Cookies Box", "Swiggy Instamart", 90, "Instamart", "2026-12-22T15:14:00+00:00"),
                    ],
                }
            ),
        },
        "iitm": {
            "college_id": "iitm",
            "name": "IIT Madras",
            "short_name": "IITM",
            "city": "Chennai",
            "hostels": ["Cauvery", "Ganga", "Sharavati"],
            "windows": _make_windows(
                {
                    "dinner-830": [
                        _seed_entry("Akshay Krishnan", "Cauvery", "Hyderabadi Chicken Dum Biryani", "Biryani Blues", 219, "Meals", "2026-12-22T14:02:00+00:00"),
                        _seed_entry("Meera Subramanian", "Sharavati", "Crisp Masala Dosa + Chutney", "Udupi Upahar", 99, "Meals", "2026-12-22T14:11:00+00:00"),
                        _seed_entry("Devansh Agarwal", "Ganga", "Personal Margherita Cheese Pizza", "Oven Story Pizza", 209, "Meals", "2026-12-22T14:19:00+00:00"),
                    ],
                    "late-1030": [
                        _seed_entry("Aishwarya Pillai", "Sharavati", "Creamy Arrabbiata Penne Pasta", "The Pasta Bowl Co.", 195, "Meals", "2026-12-22T14:37:00+00:00"),
                        _seed_entry("Raghavendra T.", "Cauvery", "Steamed Chicken Darjeeling Momos", "Wow! Momo", 149, "Meals", "2026-12-22T14:43:00+00:00"),
                    ],
                    "study-1230": [
                        _seed_entry("Sanjana Ramesh", "Sharavati", "Chilled Energy Drink Can (250ml)", "Swiggy Instamart", 125, "Instamart", "2026-12-22T15:06:00+00:00"),
                        _seed_entry("Ishaan Deshmukh", "Ganga", "Masala Ramen Noodles Twin Pack", "Swiggy Instamart", 75, "Instamart", "2026-12-22T15:17:00+00:00"),
                        _seed_entry("Vikram Aditya", "Cauvery", "Cola Zero Share Pack (2 Cans)", "Swiggy Instamart", 80, "Instamart", "2026-12-22T15:23:00+00:00"),
                    ],
                }
            ),
        },
    }


def _build_initial_recent_orders(colleges: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for college in colleges.values():
        for win in college["windows"].values():
            unlocked = len(win["joined_students"]) >= win["min_students"]
            for entry in win["joined_students"]:
                records.append(
                    {
                        "order_id": entry["order_id"],
                        "college_id": college["college_id"],
                        "college_name": college["name"],
                        "window_id": win["window_id"],
                        "window_title": win["title"],
                        "student_name": entry["student_name"],
                        "hostel": entry["hostel"],
                        "item_summary": entry["item_summary"],
                        "subtotal_inr": entry["subtotal_inr"],
                        "delivery_fee_inr": 0 if unlocked else SOLO_DELIVERY_FEE_INR,
                        "total_inr": entry["subtotal_inr"] + (0 if unlocked else SOLO_DELIVERY_FEE_INR),
                        "joined_at": entry["joined_at"],
                    }
                )
    records.sort(key=lambda r: r["joined_at"], reverse=True)
    return records[:40]


_COLLEGES: dict[str, dict[str, Any]] = _create_initial_colleges()
_RECENT_ORDERS: list[dict[str, Any]] = _build_initial_recent_orders(_COLLEGES)
_ORDERS: list[dict[str, Any]] = []


def _next_order_id() -> str:
    global _NEXT_ORDER_NUMBER
    oid = f"FLK-{_NEXT_ORDER_NUMBER}"
    _NEXT_ORDER_NUMBER += 1
    return oid


# ---------------------------------------------------------------------------
# Deterministic Computation Helpers
# ---------------------------------------------------------------------------

def _compute_window(raw_win: dict[str, Any]) -> dict[str, Any]:
    joined = list(raw_win["joined_students"])
    student_count = len(joined)
    min_students = int(raw_win["min_students"])
    unlocked = student_count >= min_students

    delivery_fee_inr = 0 if unlocked else SOLO_DELIVERY_FEE_INR
    per_student_savings_inr = SOLO_DELIVERY_FEE_INR if unlocked else 0
    student_savings_inr = student_count * per_student_savings_inr
    students_needed = max(0, min_students - student_count)
    fill_progress_pct = min(100.0, round((student_count / min_students) * 100, 1))

    recovered_gmv_inr = sum(int(s["subtotal_inr"]) for s in joined)
    solo_riders_needed = student_count
    batched_riders_used = math.ceil(student_count / MAX_ORDERS_PER_RIDER) if student_count > 0 else 0
    riders_saved = max(0, solo_riders_needed - batched_riders_used)
    cost_reduction_pct = (
        round((riders_saved / solo_riders_needed) * 100, 1)
        if solo_riders_needed > 0
        else 0.0
    )

    active_restaurants: list[str] = []
    seen_restaurants: set[str] = set()
    for s in joined:
        for r in s.get("restaurants", []):
            if r and r not in seen_restaurants:
                seen_restaurants.add(r)
                active_restaurants.append(r)

    return {
        "window_id": raw_win["window_id"],
        "title": raw_win["title"],
        "slot_label": raw_win["slot_label"],
        "closes_in_mins": raw_win["closes_in_mins"],
        "min_students": min_students,
        "student_count": student_count,
        "students_needed": students_needed,
        "fill_progress_pct": fill_progress_pct,
        "free_delivery_unlocked": unlocked,
        "solo_delivery_fee_inr": SOLO_DELIVERY_FEE_INR,
        "delivery_fee_inr": delivery_fee_inr,
        "per_student_savings_inr": per_student_savings_inr,
        "student_savings_inr": student_savings_inr,
        "active_restaurants": active_restaurants,
        "joined_students": joined,
        "total_orders": student_count,
        "solo_riders_needed": solo_riders_needed,
        "batched_riders_used": batched_riders_used,
        "riders_saved": riders_saved,
        "last_mile_cost_reduction_pct": cost_reduction_pct,
        "recovered_gmv_inr": recovered_gmv_inr,
    }


def _compute_college_metrics(raw_college: dict[str, Any]) -> dict[str, Any]:
    windows = [_compute_window(w) for w in raw_college["windows"].values()]
    total_orders = sum(w["total_orders"] for w in windows)
    solo_riders_needed = sum(w["solo_riders_needed"] for w in windows)
    batched_riders_used = sum(w["batched_riders_used"] for w in windows)
    riders_saved = max(0, solo_riders_needed - batched_riders_used)
    cost_reduction_pct = (
        round((riders_saved / solo_riders_needed) * 100, 1)
        if solo_riders_needed > 0
        else 0.0
    )
    student_savings_inr = sum(w["student_savings_inr"] for w in windows)
    recovered_gmv_inr = sum(w["recovered_gmv_inr"] for w in windows)
    unlocked_windows = sum(1 for w in windows if w["free_delivery_unlocked"])

    return {
        "college_id": raw_college["college_id"],
        "name": raw_college["name"],
        "short_name": raw_college["short_name"],
        "city": raw_college["city"],
        "hostels": list(raw_college["hostels"]),
        "active_windows": len(windows),
        "unlocked_windows": unlocked_windows,
        "total_orders": total_orders,
        "solo_riders_needed": solo_riders_needed,
        "batched_riders_used": batched_riders_used,
        "riders_saved": riders_saved,
        "last_mile_cost_reduction_pct": cost_reduction_pct,
        "student_savings_inr": student_savings_inr,
        "recovered_gmv_inr": recovered_gmv_inr,
        "windows": windows,
    }


# ---------------------------------------------------------------------------
# Public Engine API
# ---------------------------------------------------------------------------

def list_colleges() -> list[dict[str, Any]]:
    """Return list of all 5 supported colleges with hostels and live counts."""
    with _LOCK:
        summaries: list[dict[str, Any]] = []
        for raw in _COLLEGES.values():
            m = _compute_college_metrics(raw)
            summaries.append(
                {
                    "college_id": m["college_id"],
                    "name": m["name"],
                    "short_name": m["short_name"],
                    "city": m["city"],
                    "hostels": m["hostels"],
                    "active_windows": m["active_windows"],
                    "unlocked_windows": m["unlocked_windows"],
                    "total_orders": m["total_orders"],
                }
            )
        return summaries


def get_college_info(college_id: str) -> dict[str, Any]:
    """Return metadata for a single college. Raises KeyError if unknown."""
    with _LOCK:
        if college_id not in _COLLEGES:
            raise KeyError(f"Unknown college_id: {college_id}")
        raw = _COLLEGES[college_id]
        return {
            "college_id": raw["college_id"],
            "name": raw["name"],
            "short_name": raw["short_name"],
            "city": raw["city"],
            "hostels": list(raw["hostels"]),
        }


def get_campus_windows(college_id: str) -> dict[str, Any]:
    """Return active drop windows and live metrics for one college."""
    with _LOCK:
        if college_id not in _COLLEGES:
            raise KeyError(f"Unknown college_id: {college_id}")
        return _compute_college_metrics(_COLLEGES[college_id])


def place_order(
    *,
    college_id: str,
    student_name: str,
    hostel: str,
    window_id: str,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Add a student's order to the chosen college drop window deterministically."""
    cleaned_name = student_name.strip()
    cleaned_hostel = hostel.strip()
    if not cleaned_name:
        raise ValueError("student_name cannot be empty.")
    if not cleaned_hostel:
        raise ValueError("hostel cannot be empty.")
    if not items:
        raise ValueError("items cannot be empty.")

    normalized_items: list[dict[str, Any]] = []
    subtotal_inr = 0
    restaurants: list[str] = []
    seen_restaurants: set[str] = set()

    for raw_item in items:
        name = str(raw_item.get("name") or raw_item.get("item_name") or "").strip()
        restaurant = str(raw_item.get("restaurant") or "Swiggy Partner").strip()
        qty = max(1, int(raw_item.get("qty") or raw_item.get("quantity") or 1))
        price_inr = int(round(float(raw_item.get("price_inr") or raw_item.get("price") or 0)))
        if not name or price_inr <= 0:
            raise ValueError("Each item must include a valid name and positive price_inr.")

        subtotal_inr += price_inr * qty
        if restaurant not in seen_restaurants:
            seen_restaurants.add(restaurant)
            restaurants.append(restaurant)

        normalized_items.append(
            {
                "id": str(raw_item.get("id") or f"item-{uuid.uuid4().hex[:6]}"),
                "name": name,
                "restaurant": restaurant,
                "category": str(raw_item.get("category") or "Meals"),
                "price_inr": price_inr,
                "qty": qty,
                "line_total_inr": price_inr * qty,
            }
        )

    item_summary = (
        normalized_items[0]["name"]
        if len(normalized_items) == 1
        else f"{normalized_items[0]['name']} + {len(normalized_items) - 1} more"
    )

    with _LOCK:
        if college_id not in _COLLEGES:
            raise KeyError(f"Unknown college_id: {college_id}")
        raw_college = _COLLEGES[college_id]
        if window_id not in raw_college["windows"]:
            raise KeyError(f"Unknown window_id: {window_id}")

        raw_win = raw_college["windows"][window_id]
        was_unlocked = len(raw_win["joined_students"]) >= int(raw_win["min_students"])
        order_id = _next_order_id()
        joined_at = _utc_now_iso()

        entry = {
            "order_id": order_id,
            "student_name": cleaned_name,
            "hostel": cleaned_hostel,
            "items": normalized_items,
            "subtotal_inr": subtotal_inr,
            "item_summary": item_summary,
            "restaurants": restaurants,
            "joined_at": joined_at,
        }
        raw_win["joined_students"].append(entry)

        updated_window = _compute_window(raw_win)
        college_metrics = _compute_college_metrics(raw_college)
        just_unlocked = (not was_unlocked) and updated_window["free_delivery_unlocked"]

        delivery_fee_inr = updated_window["delivery_fee_inr"]
        total_paid_inr = subtotal_inr + delivery_fee_inr
        savings_inr = updated_window["per_student_savings_inr"]
        initial_status = (
            "Kitchen Preparing" if updated_window["free_delivery_unlocked"] else "Batch Filling"
        )

        # Promote any earlier orders in this same batch when the 4th student unlocks it.
        if just_unlocked:
            for existing in _ORDERS:
                if (
                    existing["college_id"] == college_id
                    and existing["window_id"] == window_id
                    and existing["status"] == "Batch Filling"
                ):
                    existing["status"] = "Kitchen Preparing"
                    existing["delivery_fee_inr"] = 0
                    existing["savings_inr"] = SOLO_DELIVERY_FEE_INR
                    existing["total_inr"] = existing["subtotal_inr"]
            for rec in _RECENT_ORDERS:
                if (
                    rec["college_id"] == college_id
                    and rec["window_id"] == window_id
                    and rec["delivery_fee_inr"] != 0
                ):
                    rec["delivery_fee_inr"] = 0
                    rec["total_inr"] = rec["subtotal_inr"]

        order_record = {
            "order_id": order_id,
            "student_name": cleaned_name,
            "college_id": college_id,
            "college_name": raw_college["name"],
            "hostel": cleaned_hostel,
            "window_id": window_id,
            "window_label": raw_win["title"],
            "items": normalized_items,
            "item_summary": item_summary,
            "subtotal_inr": subtotal_inr,
            "solo_delivery_fee_inr": SOLO_DELIVERY_FEE_INR,
            "delivery_fee_inr": delivery_fee_inr,
            "savings_inr": savings_inr,
            "total_inr": total_paid_inr,
            "free_delivery_unlocked": updated_window["free_delivery_unlocked"],
            "status": initial_status,
            "created_at": joined_at,
        }
        _ORDERS.insert(0, order_record)

        receipt = {
            "order_id": order_id,
            "college_id": college_id,
            "college_name": raw_college["name"],
            "window_id": window_id,
            "window_title": raw_win["title"],
            "student_name": cleaned_name,
            "hostel": cleaned_hostel,
            "items": normalized_items,
            "subtotal_inr": subtotal_inr,
            "solo_delivery_fee_inr": SOLO_DELIVERY_FEE_INR,
            "delivery_fee_inr": delivery_fee_inr,
            "savings_inr": savings_inr,
            "total_inr": total_paid_inr,
            "free_delivery_unlocked": updated_window["free_delivery_unlocked"],
            "just_unlocked_free_delivery": just_unlocked,
            "status": initial_status,
            "placed_at": joined_at,
        }

        _RECENT_ORDERS.insert(
            0,
            {
                "order_id": order_id,
                "college_id": college_id,
                "college_name": raw_college["name"],
                "window_id": window_id,
                "window_title": raw_win["title"],
                "student_name": cleaned_name,
                "hostel": cleaned_hostel,
                "item_summary": item_summary,
                "subtotal_inr": subtotal_inr,
                "delivery_fee_inr": delivery_fee_inr,
                "total_inr": total_paid_inr,
                "joined_at": joined_at,
            },
        )
        del _RECENT_ORDERS[40:]

    return {
        "order": dict(order_record),
        "receipt": receipt,
        "window": updated_window,
        "just_unlocked_free_delivery": just_unlocked,
        "campus_metrics": {
            k: college_metrics[k]
            for k in (
                "total_orders",
                "solo_riders_needed",
                "batched_riders_used",
                "riders_saved",
                "last_mile_cost_reduction_pct",
                "student_savings_inr",
                "recovered_gmv_inr",
            )
        },
    }


def get_orders(student_name: str | None = None) -> list[dict[str, Any]]:
    """Return placed orders newest-first, optionally filtered by student_name."""
    with _LOCK:
        if not student_name or not student_name.strip():
            return [dict(o) for o in _ORDERS]
        target = student_name.strip().lower()
        return [dict(o) for o in _ORDERS if o["student_name"].strip().lower() == target]


def cancel_order(order_id: str) -> dict[str, Any]:
    """Cancel an order if it is still in Batch Filling or Kitchen Preparing."""
    with _LOCK:
        target = next((o for o in _ORDERS if o["order_id"] == order_id), None)
        if not target:
            raise KeyError(f"Order not found: {order_id}")

        if target["status"] == "Cancelled":
            raise ValueError(f"Order {order_id} is already cancelled.")
        if target["status"] not in CANCELLABLE_STATUSES:
            raise ValueError(
                f"Order {order_id} cannot be cancelled once status is '{target['status']}'."
            )

        target["status"] = "Cancelled"
        target["cancelled_at"] = _utc_now_iso()

        raw_college = _COLLEGES[target["college_id"]]
        raw_win = raw_college["windows"][target["window_id"]]

        raw_win["joined_students"] = [
            s for s in raw_win["joined_students"] if s.get("order_id") != order_id
        ]
        _RECENT_ORDERS[:] = [r for r in _RECENT_ORDERS if r.get("order_id") != order_id]

        updated_window = _compute_window(raw_win)

        # If dropping below 4 students, revert still-preparing orders in that batch.
        if not updated_window["free_delivery_unlocked"]:
            for other in _ORDERS:
                if (
                    other["order_id"] != order_id
                    and other["college_id"] == target["college_id"]
                    and other["window_id"] == target["window_id"]
                    and other["status"] == "Kitchen Preparing"
                ):
                    other["status"] = "Batch Filling"
                    other["delivery_fee_inr"] = SOLO_DELIVERY_FEE_INR
                    other["savings_inr"] = 0
                    other["total_inr"] = other["subtotal_inr"] + SOLO_DELIVERY_FEE_INR
                    other["free_delivery_unlocked"] = False
            for rec in _RECENT_ORDERS:
                if (
                    rec["college_id"] == target["college_id"]
                    and rec["window_id"] == target["window_id"]
                ):
                    rec["delivery_fee_inr"] = SOLO_DELIVERY_FEE_INR
                    rec["total_inr"] = rec["subtotal_inr"] + SOLO_DELIVERY_FEE_INR

        college_metrics = _compute_college_metrics(raw_college)

    ops_summary = get_ops_overview()["summary"]
    return {
        "order": dict(target),
        "window": updated_window,
        "campus_metrics": {
            k: college_metrics[k]
            for k in (
                "total_orders",
                "solo_riders_needed",
                "batched_riders_used",
                "riders_saved",
                "last_mile_cost_reduction_pct",
                "student_savings_inr",
                "recovered_gmv_inr",
            )
        },
        "ops_summary": ops_summary,
    }


def advance_order(order_id: str) -> dict[str, Any]:
    """Advance an active order to the next lifecycle stage for live tracking demos."""
    with _LOCK:
        target = next((o for o in _ORDERS if o["order_id"] == order_id), None)
        if not target:
            raise KeyError(f"Order not found: {order_id}")

        current = target["status"]
        if current == "Cancelled":
            raise ValueError(f"Cancelled order {order_id} cannot be advanced.")
        if current == "Delivered":
            return {"order": dict(target), "is_terminal": True}

        try:
            idx = ORDER_STATUS_FLOW.index(current)
            next_status = ORDER_STATUS_FLOW[min(idx + 1, len(ORDER_STATUS_FLOW) - 1)]
        except ValueError:
            next_status = "Kitchen Preparing"

        target["status"] = next_status
        target["updated_at"] = _utc_now_iso()
        return {"order": dict(target), "is_terminal": next_status == "Delivered"}


def update_student_profile_records(
    *,
    old_name: str,
    new_name: str,
    college_id: str,
    hostel: str,
    room_no: str = "",
    phone: str = "",
) -> int:
    """Propagate updated student name & contact details across existing orders."""
    old_norm = old_name.strip().lower()
    cleaned_new = new_name.strip()
    cleaned_hostel = hostel.strip()
    updated_count = 0

    with _LOCK:
        for order in _ORDERS:
            if order["student_name"].strip().lower() == old_norm:
                order["student_name"] = cleaned_new
                if order["college_id"] == college_id:
                    order["hostel"] = cleaned_hostel
                if room_no:
                    order["room_no"] = room_no.strip()
                if phone:
                    order["phone"] = phone.strip()
                updated_count += 1

        for rec in _RECENT_ORDERS:
            if rec["student_name"].strip().lower() == old_norm:
                rec["student_name"] = cleaned_new
                if rec["college_id"] == college_id:
                    rec["hostel"] = cleaned_hostel

        for cid, raw_col in _COLLEGES.items():
            for raw_win in raw_col["windows"].values():
                for entry in raw_win["joined_students"]:
                    if entry["student_name"].strip().lower() == old_norm:
                        entry["student_name"] = cleaned_new
                        if cid == college_id:
                            entry["hostel"] = cleaned_hostel

    return updated_count


def get_ops_overview() -> dict[str, Any]:
    """Return cross-campus and per-college unit economics, active batches, and recent orders."""
    with _LOCK:
        per_college: list[dict[str, Any]] = []
        active_batches: list[dict[str, Any]] = []

        for raw in _COLLEGES.values():
            cm = _compute_college_metrics(raw)
            per_college.append(
                {
                    "college_id": cm["college_id"],
                    "name": cm["name"],
                    "short_name": cm["short_name"],
                    "city": cm["city"],
                    "active_windows": cm["active_windows"],
                    "unlocked_windows": cm["unlocked_windows"],
                    "total_orders": cm["total_orders"],
                    "solo_riders_needed": cm["solo_riders_needed"],
                    "batched_riders_used": cm["batched_riders_used"],
                    "riders_saved": cm["riders_saved"],
                    "last_mile_cost_reduction_pct": cm["last_mile_cost_reduction_pct"],
                    "student_savings_inr": cm["student_savings_inr"],
                    "recovered_gmv_inr": cm["recovered_gmv_inr"],
                }
            )
            for w in cm["windows"]:
                active_batches.append(
                    {
                        "college_id": cm["college_id"],
                        "college_name": cm["name"],
                        "college_short": cm["short_name"],
                        "window_id": w["window_id"],
                        "title": w["title"],
                        "closes_in_mins": w["closes_in_mins"],
                        "student_count": w["student_count"],
                        "min_students": w["min_students"],
                        "free_delivery_unlocked": w["free_delivery_unlocked"],
                        "solo_riders_needed": w["solo_riders_needed"],
                        "batched_riders_used": w["batched_riders_used"],
                        "riders_saved": w["riders_saved"],
                        "last_mile_cost_reduction_pct": w["last_mile_cost_reduction_pct"],
                        "student_savings_inr": w["student_savings_inr"],
                        "recovered_gmv_inr": w["recovered_gmv_inr"],
                        "active_restaurants": w["active_restaurants"],
                    }
                )

        total_orders = sum(c["total_orders"] for c in per_college)
        solo_riders_needed = sum(c["solo_riders_needed"] for c in per_college)
        batched_riders_used = sum(c["batched_riders_used"] for c in per_college)
        riders_saved = max(0, solo_riders_needed - batched_riders_used)
        last_mile_cost_reduction_pct = (
            round((riders_saved / solo_riders_needed) * 100, 1)
            if solo_riders_needed > 0
            else 0.0
        )
        student_savings_inr = sum(c["student_savings_inr"] for c in per_college)
        recovered_gmv_inr = sum(c["recovered_gmv_inr"] for c in per_college)
        unlocked_batches = sum(1 for b in active_batches if b["free_delivery_unlocked"])
        recent_orders = list(_RECENT_ORDERS[:20])

    return {
        "summary": {
            "total_colleges": len(per_college),
            "total_active_batches": len(active_batches),
            "unlocked_batches": unlocked_batches,
            "solo_delivery_fee_inr": SOLO_DELIVERY_FEE_INR,
            "min_students_for_free_delivery": MIN_STUDENTS_FOR_FREE_DELIVERY,
            "total_orders": total_orders,
            "solo_riders_needed": solo_riders_needed,
            "batched_riders_used": batched_riders_used,
            "riders_saved": riders_saved,
            "last_mile_cost_reduction_pct": last_mile_cost_reduction_pct,
            "rider_consolidation_ratio": (
                round(solo_riders_needed / batched_riders_used, 2)
                if batched_riders_used > 0
                else 0.0
            ),
            "student_savings_inr": student_savings_inr,
            "recovered_gmv_inr": recovered_gmv_inr,
        },
        "colleges": per_college,
        "active_batches": active_batches,
        "recent_orders": recent_orders,
    }
