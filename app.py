"""
BKK Trip Weaver — นักวางแผนเที่ยวกรุงเทพฯ ที่อ่านใจจากข้อความ
NLP application (Streamlit + Google Gemini API)

งานที่ LLM ทำในคำขอเดียว:
  1) Information extraction  : ดึงความชอบ/ข้อจำกัดจากข้อความอิสระ พร้อมหลักฐาน (คำพูดจริงของผู้ใช้)
  2) Constrained generation  : จัดแผนเที่ยวรายชั่วโมงตามงบ ความเร็ว และสถานที่ที่ผู้ใช้อัปโหลด
  3) Contextual translation  : สร้างประโยคภาษาไทยเอาตัวรอดที่เข้ากับทริปนั้น พร้อมคำอ่านและคำแปล
"""

import inspect
import io
import json
import re

import pandas as pd
import streamlit as st

# ======================================================================
# ✏️ ใส่ชื่อของตัวเองตรงนี้
# ======================================================================
AUTHOR_NAME = "จิรภัทร พุฒิไพสิฐ"
STUDENT_ID = "6940037122"

MODEL_OPTIONS = ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-2.5-flash"]

st.set_page_config(page_title="BKK Trip Weaver", page_icon="🛺", layout="wide")


def _full_width(fn) -> dict:
    """ให้ปุ่ม/ตารางกว้างเต็มช่อง ใช้ได้ทั้ง Streamlit เวอร์ชันเก่าและใหม่"""
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return {}
    if "use_container_width" in params:
        return {"use_container_width": True}
    if "width" in params:
        return {"width": "stretch"}
    return {}


FULL_BTN = _full_width(st.button)
FULL_DF = _full_width(st.dataframe)

# ----------------------------------------------------------------------
# Styling
# ----------------------------------------------------------------------
st.markdown(
    """
    <style>
    .hero {
        padding: 1.4rem 1.6rem; border-radius: 18px; margin-bottom: 1rem;
        background: linear-gradient(120deg, #ff7a59 0%, #ffb347 45%, #2ec4b6 100%);
        color: white;
    }
    .hero h1 { margin: 0; font-size: 2.1rem; color: white; }
    .hero p  { margin: .3rem 0 0 0; font-size: 1.05rem; opacity: .95; }
    .author  { font-size: .9rem; opacity: .9; margin-top: .6rem; }
    .pref-chip {
        display: inline-block; padding: .25rem .7rem; margin: .2rem;
        border-radius: 999px; background: #fff3e6; border: 1px solid #ffb347;
        font-size: .9rem; color: #7a3e00;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="hero">
      <h1>🛺 BKK Trip Weaver</h1>
      <p>เล่าสไตล์เที่ยวของคุณเป็นภาษาธรรมชาติ แล้วให้ AI ถักทอเป็นแผนเที่ยวกรุงเทพฯ รายชั่วโมง
      พร้อมวิธีเดินทาง งบประมาณ และประโยคภาษาไทยเอาตัวรอด</p>
      <div class="author">จัดทำโดย: {AUTHOR_NAME} ({STUDENT_ID})</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------------
# Sidebar: settings
# ----------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ ตั้งค่าทริป")
    days = st.slider("จำนวนวัน", 1, 5, 2)
    budget = st.number_input(
        "งบต่อคน ทั้งทริป (บาท, ไม่รวมที่พัก)", min_value=300, max_value=100000, value=3000, step=500
    )
    pace = st.radio("ความเร็วในการเที่ยว", ["ชิล ๆ", "กำลังดี", "จัดเต็ม"], index=1, horizontal=True)
    start_area = st.text_input("พักอยู่ย่านไหน / จุดเริ่มต้น", placeholder="เช่น สยาม, สุขุมวิท, ข้าวสาร")
    out_lang = st.selectbox("ภาษาของแผนเที่ยว", ["ไทย", "English"])

    st.divider()
    st.subheader("🤖 โมเดล")
    model_name = st.selectbox("Gemini model", MODEL_OPTIONS, index=0)
    temperature = st.slider("ความสร้างสรรค์ (temperature)", 0.0, 1.0, 0.6, 0.1)

    st.divider()
    st.caption(f"👤 {AUTHOR_NAME} · {STUDENT_ID}")

# ----------------------------------------------------------------------
# Inputs
# ----------------------------------------------------------------------
EXAMPLES = {
    "💑 คู่รักสายคาเฟ่": "ไปกับแฟน ชอบคาเฟ่สวย ๆ ถ่ายรูป ไม่ชอบเดินเยอะเพราะร้อน "
    "อยากดูพระอาทิตย์ตกริมแม่น้ำสักวัน กินเผ็ดได้นิดหน่อย",
    "🍜 สายกินสตรีทฟู้ด": "มากับเพื่อน 3 คน อยากกินสตรีทฟู้ดให้เยอะที่สุด ชอบเยาวราช ตลาดกลางคืน "
    "ไม่สนห้างเลย งบน้อย ใช้ BTS/MRT/เรือเป็นหลัก",
    "🏛️ First time in BKK": "First time in Bangkok with my parents (60+). We want the must-see temples "
    "and some culture, but they can't walk too much. No spicy food. Prefer air-conditioned breaks.",
}

col_in, col_up = st.columns([3, 2], gap="large")

with col_in:
    st.subheader("1️⃣ เล่าทริปในฝันของคุณ")
    ex_cols = st.columns(len(EXAMPLES))
    for c, (label, text) in zip(ex_cols, EXAMPLES.items()):
        if c.button(label, **FULL_BTN):
            st.session_state["wish"] = text
    wish = st.text_area(
        "พิมพ์ได้ทั้งไทยและอังกฤษ ยิ่งละเอียดยิ่งดี (ไปกับใคร ชอบ/ไม่ชอบอะไร ข้อจำกัด)",
        key="wish",
        height=170,
        placeholder="เช่น ไปคนเดียว ชอบพิพิธภัณฑ์กับร้านหนังสือ ตื่นสาย อยากลองกินอาหารไทยโบราณ...",
    )

with col_up:
    st.subheader("2️⃣ (ไม่บังคับ) สถานที่ที่อยากไปแน่ ๆ")
    st.caption("อัปโหลด CSV/Excel ที่มีคอลัมน์ `name` (และ `note` ถ้ามี) แอปจะพยายามใส่ทุกที่ลงในแผน")
    template = pd.DataFrame(
        {"name": ["ไอคอนสยาม", "วัดอรุณ", "ตลาดน้อย"], "note": ["อยากไปตอนเย็น", "", "ถ่ายรูปสตรีทอาร์ต"]}
    )
    st.download_button(
        "📄 ดาวน์โหลดไฟล์ตัวอย่าง",
        template.to_csv(index=False).encode("utf-8-sig"),
        "places_template.csv",
        "text/csv",
    )
    uploaded = st.file_uploader("เลือกไฟล์", type=["csv", "xlsx"], label_visibility="collapsed")


def read_places(file) -> pd.DataFrame | None:
    """อ่านไฟล์สถานที่ด้วย pandas และทำให้มีคอลัมน์ name / note เสมอ"""
    if file is None:
        return None
    try:
        if file.name.lower().endswith(".xlsx"):
            df = pd.read_excel(file)
        else:
            df = pd.read_csv(file, encoding="utf-8-sig")
    except Exception as e:  # noqa: BLE001
        st.error(f"อ่านไฟล์ไม่ได้: {e}")
        return None
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "name" not in df.columns:
        df = df.rename(columns={df.columns[0]: "name"})
    if "note" not in df.columns:
        df["note"] = ""
    df = df[["name", "note"]].dropna(subset=["name"]).fillna("")
    df["name"] = df["name"].astype(str).str.strip()
    df = df[df["name"] != ""].head(30).reset_index(drop=True)
    return df


places_df = read_places(uploaded)
if places_df is not None and not places_df.empty:
    with col_up:
        st.dataframe(places_df, **FULL_DF, hide_index=True, height=180)

# ----------------------------------------------------------------------
# Prompt
# ----------------------------------------------------------------------
SYSTEM_PROMPT = """You are "BKK Trip Weaver", an expert Bangkok local guide and travel planner.
You read a traveller's free-text wishes (Thai or English) and produce a realistic, time-ordered
Bangkok itinerary. You MUST answer with a single JSON object only, no markdown, no commentary.

Rules:
- Only include real, well-known places in Bangkok (or day-trip distance if the user explicitly asks).
- Respect every hard constraint (budget, mobility, dietary, dislikes). If you cannot, say so in "warnings".
- Order stops so travel is geographically sensible; prefer BTS/MRT/Chao Phraya boat when practical,
  otherwise walk/Grab/taxi. Give realistic travel minutes.
- Include meals at sensible times. Consider Bangkok heat: indoor/AC stops around 12:00-15:00.
- Pace: "ชิล ๆ" = 3-4 stops/day, "กำลังดี" = 5-6, "จัดเต็ม" = 7-8 (meals count as stops).
- cost_thb = estimated cost PER PERSON for that stop (tickets, food, transport to it). Integer.
- The total of cost_thb must stay within the budget.
- If the user uploaded must-visit places, include all of them unless impossible (explain in warnings).
- Opening hours and prices change: be conservative and add a short tip when unsure.
"""

JSON_SPEC = """Return JSON with exactly this structure:
{
  "trip_title": "short catchy title",
  "understanding": {
    "summary": "1-2 sentence summary of who is travelling and what they want",
    "preferences": [
      {"aspect": "e.g. companions / interests / food / mobility / budget / dislikes / timing",
       "value": "the extracted preference, normalised",
       "type": "must | prefer | avoid",
       "evidence": "the exact words from the user's text that support this (copy verbatim)"}
    ]
  },
  "day_themes": [{"day": 1, "theme": "short theme for the day"}],
  "itinerary": [
    {"day": 1, "start": "09:00", "end": "10:30", "place": "name", "area": "district/neighbourhood",
     "category": "sight | temple | food | cafe | market | shopping | nightlife | museum | rest",
     "activity": "what to do there (1 sentence)",
     "transport_from_previous": "e.g. BTS Siam -> Saphan Taksin, then Chao Phraya Express boat",
     "travel_minutes": 20, "cost_thb": 150, "tip": "practical local tip"}
  ],
  "phrases": [
    {"thai": "Thai sentence", "romanization": "easy romanization", "meaning": "meaning",
     "when_to_use": "which stop/situation in THIS itinerary"}
  ],
  "warnings": ["anything the traveller should double-check"]
}
Give 8-12 phrases that are specific to this itinerary (ordering food at the planned stops,
asking directions to the planned piers/stations, bargaining at the planned markets, dietary needs, etc.)."""


def build_prompt(wish: str, places: pd.DataFrame | None) -> str:
    lang_rule = (
        "Write all free-text fields (titles, activity, tip, meaning, when_to_use, warnings) in Thai."
        if out_lang == "ไทย"
        else "Write all free-text fields (titles, activity, tip, meaning, when_to_use, warnings) in English."
    )
    must = "None"
    if places is not None and not places.empty:
        must = "\n".join(
            f"- {r.name}" + (f" (note: {r.note})" if str(r.note).strip() else "")
            for r in places.itertuples(index=False)
        )
    return f"""{JSON_SPEC}

{lang_rule} The "thai" field of phrases must always be in Thai script.
"evidence" must be copied verbatim from the traveller's text, in its original language.

TRIP SETTINGS
- Number of days: {days}
- Budget per person for the whole trip (excluding hotel): {budget} THB
- Pace: {pace}
- Starting point / hotel area: {start_area or "not specified (assume central Bangkok, e.g. Siam)"}

MUST-VISIT PLACES (uploaded by the traveller)
{must}

TRAVELLER'S WISHES (free text)
\"\"\"{wish.strip()}\"\"\"
"""


# ----------------------------------------------------------------------
# Gemini call + parsing
# ----------------------------------------------------------------------
def parse_json(text: str) -> dict:
    """ดึง JSON ออกจากคำตอบ เผื่อโมเดลห่อด้วย ```json ... ```"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("ไม่พบ JSON ในคำตอบของโมเดล")
    return json.loads(text[start : end + 1])


def call_gemini(prompt: str) -> dict:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
    resp = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            temperature=temperature,
        ),
    )
    return parse_json(resp.text)


def to_frames(data: dict) -> dict[str, pd.DataFrame]:
    """แปลงผลลัพธ์ JSON เป็น pandas DataFrame"""
    prefs = pd.DataFrame(data.get("understanding", {}).get("preferences", []))
    for c in ["aspect", "value", "type", "evidence"]:
        if c not in prefs.columns:
            prefs[c] = ""
    prefs = prefs[["aspect", "value", "type", "evidence"]]

    itin = pd.DataFrame(data.get("itinerary", []))
    cols = ["day", "start", "end", "place", "area", "category", "activity",
            "transport_from_previous", "travel_minutes", "cost_thb", "tip"]
    for c in cols:
        if c not in itin.columns:
            itin[c] = "" if c not in ("day", "travel_minutes", "cost_thb") else 0
    itin = itin[cols]
    for c in ("day", "travel_minutes", "cost_thb"):
        itin[c] = pd.to_numeric(itin[c], errors="coerce").fillna(0).astype(int)
    itin = itin.sort_values(["day", "start"]).reset_index(drop=True)

    phrases = pd.DataFrame(data.get("phrases", []))
    for c in ["thai", "romanization", "meaning", "when_to_use"]:
        if c not in phrases.columns:
            phrases[c] = ""
    phrases = phrases[["thai", "romanization", "meaning", "when_to_use"]]

    return {"preferences": prefs, "itinerary": itin, "phrases": phrases}


# ----------------------------------------------------------------------
# Generate
# ----------------------------------------------------------------------
st.write("")
go = st.button("✨ ถักทอแผนเที่ยว", type="primary", **FULL_BTN)

if go:
    if not wish or len(wish.strip()) < 10:
        st.warning("ช่วยเล่าความต้องการอีกนิดนะ อย่างน้อยสักประโยค")
    elif "GEMINI_API_KEY" not in st.secrets:
        st.error("ยังไม่ได้ตั้งค่า `GEMINI_API_KEY` ใน Streamlit secrets (ดูวิธีใน README)")
    else:
        with st.spinner("กำลังอ่านใจคุณและจัดเส้นทาง... 🛺💨"):
            try:
                data = call_gemini(build_prompt(wish, places_df))
                st.session_state["result"] = data
                st.session_state["frames"] = to_frames(data)
                st.session_state["budget_used"] = budget
            except json.JSONDecodeError:
                st.error("โมเดลตอบกลับมาในรูปแบบที่อ่านไม่ได้ ลองกดอีกครั้ง หรือลด temperature")
            except Exception as e:  # noqa: BLE001
                st.error(f"เรียก Gemini ไม่สำเร็จ: {e}\n\nลองเปลี่ยนโมเดลในแถบด้านซ้าย หรือเช็ก API key")

# ----------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------
if "result" in st.session_state:
    data = st.session_state["result"]
    f = st.session_state["frames"]
    itin, prefs, phrases = f["itinerary"], f["preferences"], f["phrases"]
    budget_used = st.session_state["budget_used"]

    st.divider()
    st.header(f"🗺️ {data.get('trip_title', 'แผนเที่ยวของคุณ')}")

    total_cost = int(itin["cost_thb"].sum())
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("💸 ค่าใช้จ่ายโดยประมาณ", f"฿{total_cost:,}", f"{budget_used - total_cost:+,} จากงบ",
              delta_color="normal" if total_cost <= budget_used else "inverse")
    m2.metric("📍 จำนวนจุดแวะ", len(itin))
    m3.metric("🚇 เวลาเดินทางรวม", f"{int(itin['travel_minutes'].sum())} นาที")
    m4.metric("🗣️ ประโยคภาษาไทย", len(phrases))

    for w in data.get("warnings", []) or []:
        st.warning(w)

    itin_config = {
        "start": st.column_config.TextColumn("เริ่ม", width="small"),
        "end": st.column_config.TextColumn("ถึง", width="small"),
        "place": st.column_config.TextColumn("สถานที่", width="medium"),
        "area": st.column_config.TextColumn("ย่าน"),
        "category": st.column_config.TextColumn("ประเภท", width="small"),
        "activity": st.column_config.TextColumn("ทำอะไร", width="large"),
        "transport_from_previous": st.column_config.TextColumn("เดินทางจากจุดก่อน", width="large"),
        "travel_minutes": st.column_config.NumberColumn("นาที", format="%d"),
        "cost_thb": st.column_config.NumberColumn("฿/คน", format="฿%d"),
        "tip": st.column_config.TextColumn("ทิป", width="large"),
    }

    themes = {int(t.get("day", 0)): t.get("theme", "") for t in data.get("day_themes", []) or []}
    day_list = sorted(itin["day"].unique().tolist())
    tab_names = ["🧠 AI เข้าใจว่า..."] + [f"📅 วันที่ {d}" for d in day_list] + ["🗣️ ภาษาไทยเอาตัวรอด", "⬇️ ดาวน์โหลด"]
    tabs = st.tabs(tab_names)

    # --- Understanding tab
    with tabs[0]:
        st.info(data.get("understanding", {}).get("summary", ""))
        icon = {"must": "✅", "prefer": "💛", "avoid": "🚫"}
        chips = "".join(
            f'<span class="pref-chip">{icon.get(str(r.type).lower(), "•")} {r.value}</span>'
            for r in prefs.itertuples(index=False)
        )
        st.markdown(chips, unsafe_allow_html=True)
        st.write("")
        st.dataframe(
            prefs,
            **FULL_DF,
            hide_index=True,
            column_config={
                "aspect": "ด้าน",
                "value": "สิ่งที่ AI ตีความ",
                "type": "ระดับ",
                "evidence": st.column_config.TextColumn("หลักฐานจากข้อความของคุณ", width="large"),
            },
        )
        st.caption("ถ้า AI ตีความผิด ลองแก้ข้อความให้ชัดขึ้นแล้วกดสร้างใหม่")

    # --- Day tabs
    for i, d in enumerate(day_list, start=1):
        with tabs[i]:
            day_df = itin[itin["day"] == d].drop(columns=["day"])
            if themes.get(d):
                st.subheader(f"✨ {themes[d]}")
            c1, c2 = st.columns(2)
            c1.metric("ค่าใช้จ่ายวันนี้", f"฿{int(day_df['cost_thb'].sum()):,}")
            c2.metric("เวลาเดินทางวันนี้", f"{int(day_df['travel_minutes'].sum())} นาที")
            st.dataframe(day_df, **FULL_DF, hide_index=True, column_config=itin_config)
            cost_by_cat = day_df.groupby("category")["cost_thb"].sum().sort_values(ascending=False)
            if cost_by_cat.sum() > 0:
                st.caption("ค่าใช้จ่ายแยกตามประเภท")
                st.dataframe(
                    cost_by_cat.rename("cost").reset_index(),
                    **FULL_DF,
                    hide_index=True,
                    column_config={
                        "category": "ประเภท",
                        "cost": st.column_config.ProgressColumn(
                            "บาท/คน", format="฿%d", min_value=0, max_value=int(cost_by_cat.max())
                        ),
                    },
                )

    # --- Phrases tab
    with tabs[-2]:
        st.caption("ประโยคที่คัดมาให้เข้ากับจุดแวะในทริปนี้โดยเฉพาะ")
        st.dataframe(
            phrases,
            **FULL_DF,
            hide_index=True,
            column_config={
                "thai": st.column_config.TextColumn("ภาษาไทย", width="medium"),
                "romanization": st.column_config.TextColumn("คำอ่าน", width="medium"),
                "meaning": st.column_config.TextColumn("ความหมาย", width="medium"),
                "when_to_use": st.column_config.TextColumn("ใช้ตอนไหน", width="large"),
            },
        )

    # --- Download tab
    with tabs[-1]:
        st.write("ดาวน์โหลดแผนไปเปิดใน Excel / Google Sheets ได้เลย")
        d1, d2, d3 = st.columns(3)
        d1.download_button(
            "🗓️ แผนเที่ยว (CSV)",
            itin.to_csv(index=False).encode("utf-8-sig"),
            "bkk_itinerary.csv",
            "text/csv",
            **FULL_BTN,
        )
        d2.download_button(
            "🗣️ ประโยคภาษาไทย (CSV)",
            phrases.to_csv(index=False).encode("utf-8-sig"),
            "bkk_thai_phrases.csv",
            "text/csv",
            **FULL_BTN,
        )
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            itin.to_excel(xw, sheet_name="Itinerary", index=False)
            phrases.to_excel(xw, sheet_name="Thai phrases", index=False)
            prefs.to_excel(xw, sheet_name="Preferences", index=False)
        d3.download_button(
            "📦 ทุกอย่าง (Excel)",
            buf.getvalue(),
            "bkk_trip_weaver.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            **FULL_BTN,
        )
        with st.expander("ดู JSON ดิบจากโมเดล"):
            st.json(data)

    st.caption("⚠️ เวลาเปิดปิด ราคา และเวลาเดินทางเป็นค่าประมาณจาก AI กรุณาตรวจสอบก่อนเดินทางจริง")

st.markdown("---")
st.caption(f"BKK Trip Weaver · สร้างด้วย Streamlit + Google Gemini · โดย {AUTHOR_NAME}")
