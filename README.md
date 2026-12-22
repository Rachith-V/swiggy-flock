# Swiggy Flock 🛵🎓
**Scheduled Hostel-Gate Food Batching for Indian College Campuses**

Built for the **Swiggy Food for Thought Challenge 2.0**, Swiggy Flock solves campus checkout-fee friction by batching 4+ student orders from the same hostel block into scheduled Gate-Drop Windows (8:30 PM, 10:30 PM, 12:30 AM)—unlocking **₹0 delivery & platform fees** sustainably while slashing Swiggy's last-mile cost per order.

---

## 💡 The Problem
On residential college campuses, a ₹150 meal inflates to ₹198–₹225 at checkout after delivery, platform, and small-order fees. As a result, students bypass Swiggy and call local eateries that deliver to the hostel gate for ₹0.

## 🚀 Key Features
- **Dual Role-Based Portals:** Separate login flows for **Students** (multi-campus & hostel block selection across 5 Indian colleges) and **Swiggy Ops Managers**.
- **Active Gate-Drop Windows:** Live batch fill progress bars and ticking countdown timers that unlock ₹0 delivery once 4 hostelmates join.
- **Multi-Vertical Catalog:** Browse Swiggy Food meals, Instamart snack/drink add-ons, and Dineout weekend squad deals—backed by Swiggy's Streamable HTTP MCP endpoints with an ultra-fast, fail-fast caching layer.
- **Instant Client-Side Search & Filters:** Zero-latency filtering (`Meals`, `Instamart Snacks`, `Veg Only`, `Under ₹150`) and a Swiggy-style interactive cart drawer with live savings breakdowns.
- **Order Tracking, Cancellation & Profile Editing:** 4-stage live order tracker, self-serve pre-kitchen cancellation (which dynamically recalculates batch & Ops metrics), and an editable student profile.
- **Swiggy Ops & Unit-Economics Console:** Real-time dashboard tracking riders saved, last-mile cost reduction (%), student fees saved, and recovered offline-to-Swiggy GMV.

---

## 🛠️ Tech Stack
- **Backend:** Python, FastAPI, Uvicorn, HTTPX, Pydantic
- **Frontend:** HTML5, Tailwind CSS, Vanilla JavaScript
- **Integrations:** Swiggy Food, Instamart & Dineout MCP (with deterministic fallback)

---

## ⚡ Run Locally

```bash
# 1. Navigate to the backend directory
cd backend

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the server
uvicorn main:app --reload
