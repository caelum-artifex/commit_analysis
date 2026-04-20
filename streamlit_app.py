"""
Streamlit UI for the food nutrition API.
Run the FastAPI server first, then: streamlit run streamlit_app.py
"""

from __future__ import annotations

import html
import os
from typing import Any

import httpx
import streamlit as st

DEFAULT_API_BASE = os.getenv("FOOD_API_BASE", "http://127.0.0.1:8000")


def _api_base() -> str:
    return st.session_state.get("api_base", DEFAULT_API_BASE).rstrip("/")


def _fmt_dv(v: Any) -> str:
    if v is None:
        return "—"
    return f"{int(v)}%"


def _fmt_g(n: Any) -> str:
    if n is None:
        return "—"
    return f"{float(n):.1f}g"


def _fmt_mg(n: Any) -> str:
    if n is None:
        return "—"
    return f"{float(n):.0f}mg"


def _fmt_mcg(n: Any) -> str:
    if n is None:
        return "—"
    return f"{float(n):.1f}mcg"


def render_label_html(n: dict[str, Any]) -> str:
    dv = n.get("percent_daily_value") or {}
    servings = n.get("servings_per_container")
    serving_size = html.escape(str(n.get("serving_size", "")))
    foot = html.escape(str(n.get("footnote", "")))
    svc = (
        f'<div class="nf-row thick"><span class="nf-serving">Servings per container {html.escape(str(servings))}</span></div>'
        if servings is not None
        else ""
    )
    prot_dv = _fmt_dv(dv.get("protein"))
    prot_cell = f"<strong>{prot_dv}</strong>" if dv.get("protein") is not None else ""
    return f"""
<style>
.nf {{
  background: #faf8f5; color: #1a1a1a; border-radius: 4px; padding: 0.75rem 1rem;
  font-size: 0.85rem; line-height: 1.35; border: 1px solid #ccc;
  font-family: system-ui, sans-serif;
}}
.nf-title {{ font-size: 1.5rem; font-weight: 800; border-bottom: 8px solid #000; padding-bottom: 0.2rem; margin-bottom: 0.35rem; }}
.nf-row {{ display: flex; justify-content: space-between; gap: 0.5rem; border-bottom: 1px solid #333; padding: 0.2rem 0; }}
.nf-row.thick {{ border-bottom: 4px solid #000; }}
.nf-serving {{ font-weight: 700; }}
.nf-cal {{ display: flex; justify-content: space-between; border-bottom: 8px solid #000; padding: 0.35rem 0 0.25rem; font-size: 1.2rem; }}
.nf-indent {{ padding-left: 0.75rem; font-size: 0.8rem; }}
.nf-dv {{ text-align: right; font-size: 0.65rem; font-weight: 700; margin: 0.25rem 0 0; }}
.nf-foot {{ font-size: 0.68rem; margin-top: 0.5rem; color: #333; }}
</style>
<div class="nf">
  <div class="nf-title">Nutrition Facts</div>
  <div class="nf-row thick"><span class="nf-serving">Serving size {serving_size}</span></div>
  {svc}
  <div class="nf-cal"><span><strong>Calories</strong></span><strong>{n.get("calories", "")}</strong></div>
  <p class="nf-dv">% Daily Value*</p>
  <div class="nf-row thick"><span><strong>Total Fat</strong> {_fmt_g(n.get("total_fat_g"))}</span><span><strong>{_fmt_dv(dv.get("total_fat"))}</strong></span></div>
  <div class="nf-row nf-indent"><span>Saturated Fat {_fmt_g(n.get("saturated_fat_g"))}</span><span>{_fmt_dv(dv.get("saturated_fat"))}</span></div>
  <div class="nf-row nf-indent"><span>Trans Fat {_fmt_g(n.get("trans_fat_g"))}</span><span></span></div>
  <div class="nf-row"><span><strong>Cholesterol</strong> {_fmt_mg(n.get("cholesterol_mg"))}</span><span><strong>{_fmt_dv(dv.get("cholesterol"))}</strong></span></div>
  <div class="nf-row"><span><strong>Sodium</strong> {_fmt_mg(n.get("sodium_mg"))}</span><span><strong>{_fmt_dv(dv.get("sodium"))}</strong></span></div>
  <div class="nf-row thick"><span><strong>Total Carbohydrate</strong> {_fmt_g(n.get("total_carbohydrate_g"))}</span><span><strong>{_fmt_dv(dv.get("total_carbohydrate"))}</strong></span></div>
  <div class="nf-row nf-indent"><span>Dietary Fiber {_fmt_g(n.get("dietary_fiber_g"))}</span><span>{_fmt_dv(dv.get("dietary_fiber"))}</span></div>
  <div class="nf-row nf-indent"><span>Total Sugars {_fmt_g(n.get("total_sugars_g"))}</span><span></span></div>
  <div class="nf-row nf-indent"><span>Includes {_fmt_g(n.get("added_sugars_g"))} Added Sugars</span><span>{_fmt_dv(dv.get("added_sugars"))}</span></div>
  <div class="nf-row thick"><span><strong>Protein</strong> {_fmt_g(n.get("protein_g"))}</span><span>{prot_cell}</span></div>
  <div class="nf-row"><span>Vitamin D {_fmt_mcg(n.get("vitamin_d_mcg"))}</span><span>{_fmt_dv(dv.get("vitamin_d"))}</span></div>
  <div class="nf-row"><span>Calcium {_fmt_mg(n.get("calcium_mg"))}</span><span>{_fmt_dv(dv.get("calcium"))}</span></div>
  <div class="nf-row"><span>Iron {_fmt_mg(n.get("iron_mg"))}</span><span>{_fmt_dv(dv.get("iron"))}</span></div>
  <div class="nf-row"><span>Potassium {_fmt_mg(n.get("potassium_mg"))}</span><span>{_fmt_dv(dv.get("potassium"))}</span></div>
  <p class="nf-foot">{foot}</p>
</div>
"""


def analyze_food(api_base: str, file_bytes: bytes, content_type: str) -> dict[str, Any]:
    with httpx.Client(timeout=120.0) as client:
        files = {"file": ("food.jpg", file_bytes, content_type)}
        r = client.post(f"{api_base}/api/analyze-food", files=files)
        r.raise_for_status()
        return r.json()


def food_chat(api_base: str, nutrition: dict[str, Any], messages: list[dict[str, str]]) -> str:
    payload = {"nutrition": nutrition, "messages": messages}
    with httpx.Client(timeout=120.0) as client:
        r = client.post(f"{api_base}/api/food-chat", json=payload)
        r.raise_for_status()
        data = r.json()
        return data.get("message", "")


def init_state() -> None:
    if "nutrition" not in st.session_state:
        st.session_state.nutrition = None
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "api_base" not in st.session_state:
        st.session_state.api_base = DEFAULT_API_BASE
    if "chat_awaiting_reply" not in st.session_state:
        st.session_state.chat_awaiting_reply = False


def main() -> None:
    # Must be the first Streamlit command (before session_state / other widgets).
    st.set_page_config(
        page_title="Nibble — Food & Nutrition",
        page_icon="🥗",
        layout="wide",
    )

    init_state()

    st.title("Nibble")
    st.caption(
        "Upload a meal photo for an FDA-style nutrition estimate, then chat about it. "
        "Estimates come from AI vision—not lab testing."
    )

    with st.sidebar:
        st.subheader("API")
        st.session_state.api_base = st.text_input(
            "Backend base URL",
            value=st.session_state.api_base,
            help="FastAPI server, e.g. http://127.0.0.1:8000",
        )
        try:
            with httpx.Client(timeout=5.0) as c:
                hb = c.get(f"{_api_base()}/health")
            if hb.status_code == 200:
                st.success("Backend reachable")
            else:
                st.warning(f"Health check: HTTP {hb.status_code}")
        except Exception as e:
            st.error(f"Cannot reach backend: {e}")

        st.markdown(
            "[FDA: Nutrition Facts Label](https://www.fda.gov/food/nutrition-facts-label/how-understand-and-use-nutrition-facts-labell)"
        )

    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.subheader("Photo")
        uploaded = st.file_uploader(
            "Choose an image",
            type=["jpg", "jpeg", "png", "webp", "gif"],
        )
        if uploaded is not None:
            st.image(uploaded, use_container_width=True)
            raw = uploaded.getvalue()
            ctype = uploaded.type or "image/jpeg"

            b1, b2 = st.columns(2)
            with b1:
                if st.button("Analyze meal", type="primary", use_container_width=True):
                    st.session_state.pop("analyze_error", None)
                    try:
                        data = analyze_food(_api_base(), raw, ctype)
                        st.session_state.pop("analyze_error", None)
                        st.session_state.nutrition = data
                        st.session_state.chat_awaiting_reply = False
                        name = data.get("food_name", "this meal")
                        st.session_state.messages = [
                            {
                                "role": "assistant",
                                "content": (
                                    f'Here’s what I’m seeing for “{name}.” What would you like to know—'
                                    "portion size, sodium, or how to balance the rest of your day?"
                                ),
                            }
                        ]
                    except httpx.HTTPStatusError as e:
                        st.session_state.analyze_error = _err_body(e)
                    except Exception as e:
                        st.session_state.analyze_error = str(e)

            with b2:
                if st.button("Clear", use_container_width=True):
                    st.session_state.nutrition = None
                    st.session_state.messages = []
                    st.session_state.chat_awaiting_reply = False
                    st.session_state.pop("analyze_error", None)

        err = st.session_state.get("analyze_error")
        if err:
            st.error(err)

    with col_right:
        st.subheader("Nutrition Facts (estimate)")
        n = st.session_state.nutrition
        if n is None:
            st.info("Your label will appear after you analyze a photo.")
        else:
            st.markdown(f"**{n.get('food_name', 'Meal')}**")
            st.markdown(render_label_html(n), unsafe_allow_html=True)
            st.markdown("##### Summary")
            st.info(n.get("health_summary", ""))
            st.markdown("##### Confidence")
            st.warning(n.get("confidence_note", ""))

    st.divider()
    st.subheader("Chat")

    nutrition_ready = st.session_state.nutrition is not None

    # 1) Show full history (user bubble appears on the run right after we append + rerun).
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # 2) If we just appended a user message, fetch the assistant reply (spinner here).
    if nutrition_ready and st.session_state.chat_awaiting_reply:
        last = st.session_state.messages[-1] if st.session_state.messages else None
        if last and last["role"] == "user":
            assistant_text: str | None = None
            with st.chat_message("assistant"):
                with st.spinner("Thinking…"):
                    try:
                        assistant_text = food_chat(
                            _api_base(),
                            st.session_state.nutrition,
                            st.session_state.messages,
                        )
                    except httpx.HTTPStatusError as e:
                        assistant_text = (
                            f"Sorry—something went wrong ({e.response.status_code}). {_err_body(e)}"
                        )
                    except Exception as e:
                        assistant_text = f"Sorry—could not reach the chat API: {e}"
                if assistant_text is not None:
                    st.markdown(assistant_text)
            if assistant_text is not None:
                st.session_state.messages.append({"role": "assistant", "content": assistant_text})
            st.session_state.chat_awaiting_reply = False
            st.rerun()

    # 3) Input stays at the bottom; one stable widget avoids remount glitches.
    prompt = st.chat_input(
        "Analyze a meal first to chat…"
        if not nutrition_ready
        else "Ask about portions, swaps, or how this fits your day…",
        disabled=not nutrition_ready,
        key="nibble_chat_input",
    )

    if prompt and nutrition_ready:
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.session_state.chat_awaiting_reply = True
        st.rerun()


def _err_body(e: httpx.HTTPStatusError) -> str:
    try:
        j = e.response.json()
        d = j.get("detail")
        if isinstance(d, str):
            return d
        if isinstance(d, list):
            return "; ".join(str(x) for x in d)
        return str(d)
    except Exception:
        return e.response.text or str(e)


if __name__ == "__main__":
    main()
