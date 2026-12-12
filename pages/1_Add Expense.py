import uuid
from datetime import datetime

import streamlit as st

from tracker_core import CATS, get_session_items, require_login, save_items, suggest_category


st.set_page_config(page_title="Add Expense", page_icon="➕", layout="wide")
require_login(st)
st.title("➕ Add Expense")

items = get_session_items(st)
date = st.date_input("Date", datetime.today())
amount = st.number_input("Amount", min_value=0.0, step=10.0)
description = st.text_input("Description", placeholder="Example: Swiggy")

can_predict = amount > 0 and bool(description.strip())

if can_predict:
    suggested_category, source, _confidence = suggest_category(
        amount,
        date.strftime("%Y-%m-%d"),
        description,
    )
    if source == "keyword":
        st.info(f"🔎 Suggested category (keyword match): **{suggested_category}**")
    else:
        st.info(
            f"🤖 Prototype ML suggestion: **{suggested_category}** "
            "(experimental, may be inaccurate)"
        )
else:
    suggested_category = "General"
    st.caption("Enter an amount and description to get a category suggestion.")

if can_predict and st.checkbox("Use suggested category", value=True):
    category = suggested_category
    st.write(f"Selected category: **{category}**")
else:
    category = st.selectbox("Category", CATS)

if st.button("Add Expense", type="primary"):
    if amount <= 0:
        st.error("Amount must be greater than 0.")
    elif not description.strip():
        st.error("Please enter a description.")
    else:
        items.append({
            "id": str(uuid.uuid4())[:8],
            "date": date.strftime("%Y-%m-%d"),
            "amount": amount,
            "category": category,
            "description": description.strip()
        })
        save_items(items)
        st.success(f"Expense added successfully! Category: {category}")
