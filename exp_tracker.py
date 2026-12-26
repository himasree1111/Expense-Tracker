
from datetime import datetime
import json
import time

import pandas as pd
import plotly.express as px
import streamlit as st

from tracker_core import get_dataframe, get_session_items, render_sidebar, require_login
from categories import map_category


st.set_page_config(
    page_title="Smart Expense Tracker",
    page_icon="💰",
    layout="wide"
)

require_login(st)

items = get_session_items(st)

st.title("💰 Smart Expense Tracker")
st.caption("Expense management + analytics + ML category prediction")

st.header("📊 Dashboard")
df = get_dataframe(items)

with st.expander("Ask your spending assistant", expanded=True):
    st.caption("Ask about daily, weekly, monthly, category-wise spending, trends, and savings. Only summarized totals are sent to Gemini.")
    question = st.text_input(
        "Your question",
        placeholder="Which category did I spend the most on this month?",
        key="spending_question"
    )

    if st.button("Ask", type="primary", key="ask_spending_assistant"):
        if not question.strip():
            st.warning("Enter a question first.")
        elif df.empty:
            st.warning("No expense data is available yet.")
        else:
            try:
                llm_config = st.secrets["gemini"]
                api_key = llm_config["api_key"]
                model = llm_config.get("model", "gemini-3.5-flash")
            except (KeyError, FileNotFoundError):
                st.error("Add a [gemini] section with api_key to .streamlit/secrets.toml.")
            else:
                try:
                    from google import genai

                    # Use aggregates only; don't send transaction descriptions.
                    expense_df = df.copy()
                    expense_df["date"] = pd.to_datetime(
                        expense_df["date"], errors="coerce"
                    )
                    expense_df["amount"] = pd.to_numeric(
                        expense_df["amount"], errors="coerce"
                    )
                    expense_df = expense_df.dropna(
                        subset=["date", "amount", "category"]
                    )
                    expense_df["category"] = expense_df["category"].map(map_category)
                    expense_df = expense_df[expense_df["amount"] > 0]

                    if expense_df.empty:
                        raise ValueError("No valid expense data is available yet.")

                    expense_df["month"] = expense_df["date"].dt.strftime("%Y-%m")

                    monthly = expense_df.groupby(
                        "month", as_index=False
                    )["amount"].sum()

                    monthly_category = expense_df.groupby(
                        ["month", "category"], as_index=False
                    )["amount"].sum()

                    today = pd.Timestamp.today().normalize()
                    seven_day_start = today - pd.Timedelta(days=6)

                    last_7_days_df = expense_df[
                        expense_df["date"].between(seven_day_start, today + pd.Timedelta(days=1) - pd.Timedelta(seconds=1))
                    ]

                    last_7_days_total = float(last_7_days_df["amount"].sum())

                    last_7_days_by_category = last_7_days_df.groupby(
                        "category", as_index=False
                    )["amount"].sum()

                    recent_date = expense_df["date"].max()

                    recent = expense_df[
                        expense_df["date"] >= recent_date - pd.Timedelta(days=55)
                    ].copy()

                    recent["week"] = (
                        recent["date"]
                        .dt.to_period("W-SUN")
                        .dt.start_time
                        .dt.strftime("%Y-%m-%d")
                    )

                    weekly = recent.groupby(
                        "week", as_index=False
                    )["amount"].sum()

                    daily_df = expense_df[
                        expense_df["date"] >= recent_date - pd.Timedelta(days=29)
                    ].copy()

                    daily_df["date"] = daily_df["date"].dt.strftime("%Y-%m-%d")

                    daily = daily_df.groupby(
                        "date", as_index=False
                    )["amount"].sum()

                    category_totals = expense_df.groupby(
                        "category", as_index=False
                    )["amount"].sum()

                    monthly_values = monthly.sort_values("month")
                    latest = monthly_values.iloc[-1]
                    previous = (
                        monthly_values.iloc[-2]
                        if len(monthly_values) > 1
                        else None
                    )

                    spending_data = {
                        "currency": "INR",
                        "current_date": today.strftime("%Y-%m-%d"),
                        "total_spending": round(
                            float(expense_df["amount"].sum()), 2
                        ),
                        "transaction_count": int(len(expense_df)),
                        "last_7_calendar_days": {
                            "from": seven_day_start.strftime("%Y-%m-%d"),
                            "through": today.strftime("%Y-%m-%d"),
                            "total": round(last_7_days_total, 2),
                            "category_totals": last_7_days_by_category.to_dict(
                                orient="records"
                            ),
                        },
                        "monthly_totals": monthly.to_dict(orient="records"),
                        "monthly_category_totals": monthly_category.to_dict(
                            orient="records"
                        ),
                        "weekly_totals_last_8_weeks": weekly.to_dict(
                            orient="records"
                        ),
                        "daily_totals_last_30_days": daily.to_dict(
                            orient="records"
                        ),
                        "overall_category_totals": category_totals.to_dict(
                            orient="records"
                        ),
                        "monthly_comparison": {
                            "latest_month": latest["month"],
                            "latest_month_spending": round(
                                float(latest["amount"]), 2
                            ),
                            "previous_month": (
                                previous["month"]
                                if previous is not None
                                else None
                            ),
                            "previous_month_spending": (
                                round(float(previous["amount"]), 2)
                                if previous is not None
                                else None
                            ),
                        },
                    }

                    chat_key = f"spending_chat_{st.session_state['user']['id']}"
                    history = st.session_state.setdefault(chat_key, [])

                    prior_turns = "\n".join(
                        f"User: {turn['question']}\nAssistant: {turn['answer']}"
                        for turn in history[-6:]
                    )

                    prompt = f"""
                    You are a friendly, intelligent and professional personal
                    finance assistant integrated into a Smart Expense Tracker.

                    Your job is to help users understand their spending habits,
                    manage budgets, identify trends and make better financial decisions.

                    CURRENT DATE: {today.strftime("%d %B %Y")}
                    CURRENCY: Indian Rupees (INR)

                    USER'S FINANCIAL DATA:
                    {json.dumps(spending_data)}

                    PREVIOUS CONVERSATION:
                    {prior_turns if prior_turns else "No previous conversation."}

                    USER'S QUESTION:
                    {question.strip()}

                    INSTRUCTIONS:

                    1. UNDERSTAND THE QUESTION
                    - Identify whether the user is asking about daily, weekly,
                    monthly, category-wise or overall spending.
                    - Interpret words like today, yesterday, this week and
                    this month relative to the current date provided above.
                    - Never confuse the latest recorded transaction date
                    with the current date.

                    2. GIVE NATURAL ANSWERS
                    - Respond like a helpful human financial assistant.
                    - Start with a direct answer to the question.
                    - Use complete sentences instead of fragmented statements.
                    - Avoid unnecessary technical explanations.
                    - Do not return incomplete dates, isolated numbers or
                    confusing bullet points.

                    3. ANALYZE SPENDING
                    - Identify high-spending categories.
                    - Compare spending across available periods.
                    - Highlight increases and decreases.
                    - Identify spending patterns.
                    - Calculate averages when sufficient data is available.

                    4. PROVIDE USEFUL SUGGESTIONS
                    - Give practical ways to reduce unnecessary expenses.
                    - Suggest realistic spending limits.
                    - Explain how the user can manage their remaining budget.
                    - Make recommendations based on actual available data.

                    5. BE ACCURATE
                    - Never invent transactions, budgets or amounts.
                    - Use only the supplied financial data.
                    - If information is unavailable, explain what is missing.
                    - If no expenses exist in the requested period, clearly
                    state that no expenses were recorded.
                    - Never claim that the user is within a budget unless
                    an actual budget value is supplied.

                    6. RESPONSE FORMAT
                    - Give a clear and direct opening statement.
                    - Include relevant amounts in ₹.
                    - Use bullet points when explaining multiple insights.
                    - Include a short practical recommendation where useful.
                    - Keep answers conversational, informative and concise.

                    7. FOR QUESTIONS ASKING FOR SUGGESTIONS
                    - Always provide the exact number of suggestions requested.
                    - Explain each suggestion in 2-3 complete sentences.
                    - Never stop in the middle of a sentence.

                    Remember: Your purpose is not just to report numbers.
                    Help the user understand what those numbers mean.
                    """

                    # Retry temporary server overload errors.
                    response = None

                    with genai.Client(api_key=api_key) as client:
                        for attempt in range(3):
                            try:
                                response = client.models.generate_content(
                                    model=model,
                                    contents=prompt,
                                    config={
                                        "max_output_tokens": 1500,
                                        "temperature": 0.4,
                                        "thinking_config": {
                                            "thinking_level": "LOW"
                                        }
                                    }
                                )
                                break

                            except Exception as exc:
                                error = str(exc)

                                if (
                                    "503" in error
                                    or "UNAVAILABLE" in error
                                ):
                                    if attempt < 2:
                                        wait_time = 2 * (attempt + 1)
                                        st.warning(
                                            f"Gemini is temporarily busy. "
                                            f"Retrying in {wait_time} seconds..."
                                        )
                                        time.sleep(wait_time)
                                    else:
                                        st.error(
                                            "Gemini is currently experiencing "
                                            "high demand. Please try again later."
                                        )

                                elif (
                                    "429" in error
                                    or "RESOURCE_EXHAUSTED" in error
                                ):
                                    st.warning(
                                        "Gemini API quota reached. "
                                        "Please try again later."
                                    )
                                    break

                                else:
                                    raise

                    if response is not None:
                        if response.text:
                            answer = response.text.strip()

                            history.append({
                                "question": question.strip(),
                                "answer": answer
                            })

                            st.session_state[chat_key] = history[-8:]

                            # Check whether the response was cut off.
                            if response.candidates:
                                finish_reason = str(
                                    response.candidates[0].finish_reason
                                )

                                if "MAX_TOKENS" in finish_reason:
                                    st.warning(
                                        "The response reached its output-token "
                                        "limit and may be incomplete. "
                                        "You can ask Gemini to continue."
                                    )

                        else:
                            st.warning("Gemini returned an empty response.")

                except Exception as exc:
                    error = str(exc)

                    if "429" in error or "RESOURCE_EXHAUSTED" in error:
                        st.warning(
                            "Gemini API quota reached. Please try again later."
                        )
                    else:
                        st.error(f"Could not get an answer from Gemini: {exc}")

    chat_key = f"spending_chat_{st.session_state['user']['id']}"

    for turn in st.session_state.get(chat_key, []):
        st.markdown(f"**You:** {turn['question']}")
        st.markdown(f"**Assistant:** {turn['answer']}")

    if (
        st.session_state.get(chat_key)
        and st.button("Clear conversation", key="clear_spending_chat")
    ):
        st.session_state.pop(chat_key, None)
        st.rerun()


if df.empty:
    st.info("No expenses yet. Add your first expense!")
else:
    total = df["amount"].sum()
    count = len(df)
    average = df["amount"].mean()

    current_month = datetime.today().strftime("%Y-%m")
    month_df = df[df["date"].dt.strftime("%Y-%m") == current_month]
    month_total = month_df["amount"].sum()

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Spending", f"₹{total:,.2f}")
    col2.metric("This Month", f"₹{month_total:,.2f}")
    col3.metric("Transactions", count)
    col4.metric("Average Expense", f"₹{average:,.2f}")

    st.divider()
    st.subheader("Spending by Category")

    # Aggregate the display label only; transaction records retain their source category.
    category_df = (
        df.assign(category=df["category"].map(map_category))
        .groupby("category")["amount"]
        .sum()
        .reset_index()
    )

    col1, col2 = st.columns(2)

    with col1:
        category_chart = px.pie(
            category_df,
            names="category",
            values="amount",
            title="Category Distribution"
        )
        st.plotly_chart(category_chart, use_container_width=True)

    with col2:
        monthly_df = (
            df.assign(month=df["date"].dt.strftime("%Y-%m"))
            .groupby("month")["amount"]
            .sum()
            .reset_index()
        )

        monthly_chart = px.bar(
            monthly_df,
            x="month",
            y="amount",
            title="Monthly Spending"
        )
        st.plotly_chart(monthly_chart, use_container_width=True)

    st.subheader("Recent Expenses")

    recent = df.sort_values("date", ascending=False).head(10)

    st.dataframe(
        recent[["date", "amount", "category", "description"]],
        use_container_width=True,
        hide_index=True
    )

render_sidebar(st)
