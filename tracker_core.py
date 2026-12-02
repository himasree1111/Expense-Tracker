import json
import os
from pathlib import Path

import pandas as pd
from datetime import datetime
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


DATA_FILE = "expenses.json"
BASE_DIR = Path(__file__).resolve().parent
DATASET_FILE = BASE_DIR / "Personal_Finance_Dataset.csv"

CATS = [
    "General",
    "Food",
    "Food & Drink",
    "Transport",
    "Travel",
    "Shopping",
    "Bills",
    "Rent",
    "Utilities",
    "Health & Fitness",
    "Salary",
    "Entertainment",
    "Other"
]

# Simple keyword rules for common merchants. These are checked before the ML model.
KEYWORD_RULES = {
    "Food & Drink": ["swiggy", "zomato", "restaurant", "cafe", "coffee", "pizza", "grocery"],
    "Travel": ["uber", "ola", "flight", "train", "metro", "petrol", "fuel", "hotel"],
    "Utilities": ["electricity", "wifi", "internet", "recharge", "water bill"],
    "Rent": ["rent", "landlord"],
    "Shopping": ["amazon", "flipkart", "myntra", "mall", "clothes"],
    "Health & Fitness": ["gym", "pharmacy", "doctor", "medicine"],
    "Entertainment": ["netflix", "spotify", "movie", "concert"],
}


def load_dataset_items():
    dataset = pd.read_csv(DATASET_FILE)
    required_columns = {
        "Date",
        "Transaction Description",
        "Category",
        "Amount",
        "Type"
    }
    missing_columns = required_columns.difference(dataset.columns)
    if missing_columns:
        raise ValueError(
            "Dataset is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    expense_rows = dataset[
        dataset["Type"].astype("string").str.strip().str.casefold() == "expense"
    ]
    items = []

    for row_index, row in expense_rows.iterrows():
        date = pd.to_datetime(row["Date"], errors="coerce")
        amount = pd.to_numeric(row["Amount"], errors="coerce")
        description = str(row["Transaction Description"]).strip()
        category = str(row["Category"]).strip()

        if pd.isna(date) or pd.isna(amount) or not description or not category:
            raise ValueError(
                f"Invalid expense data on CSV row {row_index + 2}."
            )

        items.append({
            "id": f"dataset-{row_index + 2}",
            "date": date.strftime("%Y-%m-%d"),
            "amount": float(amount),
            "category": category,
            "description": description
        })

    return items


def load_items():
    if not os.path.exists(DATA_FILE):
        return load_dataset_items()

    try:
        with open(DATA_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return []


def save_items(items):
    with open(DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(items, file, ensure_ascii=False, indent=2)


def get_dataframe(items):
    columns = ["id", "date", "amount", "category", "description"]

    if not items:
        return pd.DataFrame(columns=columns)

    dataframe = pd.DataFrame(items)
    dataframe["date"] = pd.to_datetime(dataframe["date"], errors="coerce")
    dataframe["amount"] = pd.to_numeric(dataframe["amount"], errors="coerce")
    return dataframe


def _training_rows():
    dataset = pd.read_csv(DATASET_FILE)
    required_columns = {"Date", "Transaction Description", "Category", "Amount", "Type"}
    missing_columns = required_columns.difference(dataset.columns)
    if missing_columns:
        raise ValueError(
            "Dataset is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    expenses = dataset[
        dataset["Type"].astype("string").str.strip().str.casefold() == "expense"
    ].copy()
    expenses["date"] = pd.to_datetime(expenses["Date"], errors="coerce")
    expenses["amount"] = pd.to_numeric(expenses["Amount"], errors="coerce")
    expenses["description"] = expenses["Transaction Description"].fillna("").astype(str).str.strip()
    expenses["category"] = expenses["Category"].fillna("").astype(str).str.strip()
    expenses = expenses.dropna(subset=["date", "amount"])
    expenses = expenses[
        expenses["description"].ne("") & expenses["category"].ne("")
    ].copy()
    expenses["weekend"] = expenses["date"].dt.weekday.ge(5).astype(int)
    if expenses.empty:
        raise ValueError("The CSV contains no valid expense rows to train the category model.")
    return expenses[["description", "amount", "weekend"]], expenses["category"]


def train_model():
    features, categories = _training_rows()
    preprocess = ColumnTransformer(
        transformers=[
            ("description", TfidfVectorizer(ngram_range=(1, 2), min_df=1), "description"),
            ("numeric", StandardScaler(), ["amount", "weekend"]),
        ]
    )
    model = Pipeline([
        ("features", preprocess),
        ("classifier", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
    model.fit(features, categories)
    return model


MODEL = train_model()


def predict_category(amount, date, description=""):
    """ML prediction. Returns (category, confidence %).

    Note: on the public dataset this model scores about chance level, so treat
    it as an experimental prototype suggestion.
    """
    date_obj = datetime.strptime(date, "%Y-%m-%d")
    weekend = 1 if date_obj.weekday() >= 5 else 0
    features = pd.DataFrame([{
        "description": str(description).strip(),
        "amount": float(amount),
        "weekend": weekend,
    }])

    prediction = MODEL.predict(features)[0]
    probabilities = MODEL.predict_proba(features)[0]
    confidence = max(probabilities) * 100

    return prediction, confidence


def keyword_category(description):
    """Return a category if the description contains a known keyword, else None."""
    text = str(description).lower()
    for category, words in KEYWORD_RULES.items():
        if any(word in text for word in words):
            return category
    return None


def suggest_category(amount, date, description=""):
    """Keyword rules first, ML model as fallback.

    Returns (category, source, confidence), where source is "keyword" or "model".
    Confidence is None for keyword matches.
    """
    matched = keyword_category(description)
    if matched:
        return matched, "keyword", None

    prediction, confidence = predict_category(amount, date, description)
    return prediction, "model", confidence


def get_session_items(st):
    if "items" not in st.session_state:
        st.session_state["items"] = load_items()
    return st.session_state["items"]


def render_sidebar(st):
    st.sidebar.divider()
    st.sidebar.caption("Smart Expense Tracker v2")
    st.sidebar.caption("Python • Streamlit • JSON • Pandas • ML")