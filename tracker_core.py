import hashlib
import hmac
import secrets
from pathlib import Path

import pandas as pd
from datetime import datetime
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from categories import CATS, map_category


BASE_DIR = Path(__file__).resolve().parent
DATASET_FILE = BASE_DIR / "Personal_Finance_Dataset.csv"
PASSWORD_ITERATIONS = 310_000


def _db_connection():
    """Connect to the MySQL database configured in Streamlit secrets."""
    import mysql.connector

    settings = st_secrets_mysql()
    return mysql.connector.connect(**settings)


def st_secrets_mysql():
    """Read database settings without embedding credentials in source code."""
    import streamlit as st

    try:
        config = st.secrets["mysql"]
        return {
            "host": config["host"],
            "port": int(config.get("port", 3306)),
            "user": config["user"],
            "password": config["password"],
            "database": config["database"],
        }
    except (KeyError, FileNotFoundError) as exc:
        raise RuntimeError(
            "MySQL settings are missing. Add a [mysql] section to "
            ".streamlit/secrets.toml; see README.md."
        ) from exc


def ensure_database_tables():
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                full_name VARCHAR(120) NOT NULL,
                email VARCHAR(254) NOT NULL UNIQUE,
                password_salt CHAR(32) NULL,
                password_hash CHAR(64) NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
        """)
        # Upgrade databases created by an earlier version of the app.
        cursor.execute("SHOW COLUMNS FROM users LIKE 'full_name'")
        if cursor.fetchone() is None:
            cursor.execute(
                "ALTER TABLE users ADD COLUMN full_name VARCHAR(120) NOT NULL DEFAULT ''"
            )
        cursor.execute("SHOW COLUMNS FROM users LIKE 'password_salt'")
        password_salt_column = cursor.fetchone()
        cursor.execute("SHOW COLUMNS FROM users LIKE 'password_hash'")
        password_hash_column = cursor.fetchone()
        if (password_salt_column and password_salt_column[2] == "NO") or (
            password_hash_column and password_hash_column[2] == "NO"
        ):
            cursor.execute(
                "ALTER TABLE users MODIFY password_salt CHAR(32) NULL, "
                "MODIFY password_hash CHAR(64) NULL"
            )
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                user_id BIGINT UNSIGNED NOT NULL,
                expense_id VARCHAR(64) NOT NULL,
                expense_date DATE NOT NULL,
                amount DECIMAL(12, 2) NOT NULL,
                category VARCHAR(100) NOT NULL,
                description TEXT NOT NULL,
                PRIMARY KEY (user_id, expense_id),
                CONSTRAINT fk_expenses_user FOREIGN KEY (user_id)
                    REFERENCES users(id) ON DELETE CASCADE
            ) ENGINE=InnoDB
        """)
        connection.commit()
    finally:
        connection.close()


def _password_hash(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PASSWORD_ITERATIONS
    ).hex()


def register_user(full_name, email, password):
    full_name = full_name.strip()
    email = email.strip().lower()
    if not full_name:
        return False, "Enter your name."
    if len(full_name) > 120:
        return False, "Name must be 120 characters or fewer."
    if not email or "@" not in email:
        return False, "Enter a valid email address."
    if len(password) < 8:
        return False, "Use a password with at least 8 characters."

    salt = secrets.token_bytes(16).hex()
    password_digest = _password_hash(password, salt)
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO users (full_name, email, password_salt, password_hash) "
            "VALUES (%s, %s, %s, %s)",
            (full_name, email, salt, password_digest),
        )
        connection.commit()
        return True, "Account created. You can now log in."
    except Exception as exc:
        connection.rollback()
        if getattr(exc, "errno", None) == 1062:
            return False, "An account with that email already exists."
        raise
    finally:
        connection.close()


def authenticate_user(email, password):
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id, full_name, email, password_salt, password_hash "
            "FROM users WHERE email = %s",
            (email.strip().lower(),),
        )
        row = cursor.fetchone()
    finally:
        connection.close()

    if (
        not row
        or not row[3]
        or not row[4]
        or not hmac.compare_digest(_password_hash(password, row[3]), row[4])
    ):
        return None
    return {"id": row[0], "name": row[1], "email": row[2]}


def require_login(st):
    """Show login/sign-up forms and stop the page until a user is authenticated."""
    try:
        ensure_database_tables()
    except Exception as exc:
        st.error(f"Could not connect to MySQL: {exc}")
        st.info("Create the database and configure .streamlit/secrets.toml as described in README.md.")
        st.stop()

    if "user" not in st.session_state:
        st.title("🔐 Smart Expense Tracker")
        st.caption("Log in or create an account to manage your private expenses.")
        login_tab, signup_tab = st.tabs(["Log in", "Create account"])
        with login_tab:
            with st.form("login_form"):
                email = st.text_input("Email", key="login_email")
                password = st.text_input("Password", type="password", key="login_password")
                submitted = st.form_submit_button("Log in", type="primary")
            if submitted:
                try:
                    user = authenticate_user(email, password)
                    if user:
                        st.session_state["user"] = user
                        st.session_state.pop("items", None)
                        st.rerun()
                    st.error("Email or password is incorrect.")
                except Exception as exc:
                    st.error(f"Login failed: {exc}")
        with signup_tab:
            with st.form("signup_form"):
                full_name = st.text_input("Name", key="signup_name")
                email = st.text_input("Email", key="signup_email")
                password = st.text_input(
                    "Password (8 characters minimum)",
                    type="password",
                    key="signup_password",
                )
                confirm = st.text_input("Confirm password", type="password")
                submitted = st.form_submit_button("Create account", type="primary")
            if submitted:
                if password != confirm:
                    st.error("The passwords do not match.")
                else:
                    try:
                        success, message = register_user(full_name, email, password)
                        (st.success if success else st.error)(message)
                    except Exception as exc:
                        st.error(f"Could not create account: {exc}")
        st.stop()

    st.sidebar.caption(
        f"Signed in as {st.session_state['user']['name']} "
        f"({st.session_state['user']['email']})"
    )
    if st.sidebar.button("Log out"):
        st.session_state.pop("user", None)
        st.session_state.pop("items", None)
        st.rerun()

# Simple keyword rules for common merchants. These are checked before the ML model.
KEYWORD_RULES = {
    "Food & Drink": ["swiggy", "zomato", "restaurant", "cafe", "coffee", "pizza", "grocery"],
    "Travel": ["uber", "ola", "flight", "train", "metro", "petrol", "fuel", "hotel"],
    "Housing & Utilities": [
        "rent", "landlord", "electricity", "wifi", "internet", "recharge", "water bill"
    ],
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


def load_items(user_id):
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """SELECT expense_id, expense_date, amount, category, description
               FROM expenses WHERE user_id = %s ORDER BY expense_date DESC""",
            (user_id,),
        )
        return [
            {
                "id": row[0],
                "date": row[1].strftime("%Y-%m-%d"),
                "amount": float(row[2]),
                "category": row[3],
                "description": row[4],
            }
            for row in cursor.fetchall()
        ]
    finally:
        connection.close()


def save_items(items):
    import streamlit as st

    user = st.session_state.get("user")
    if not user:
        raise RuntimeError("Log in before saving expenses.")
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM expenses WHERE user_id = %s", (user["id"],))
        if items:
            cursor.executemany(
                """INSERT INTO expenses
                   (user_id, expense_id, expense_date, amount, category, description)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                [
                    (user["id"], item["id"], item["date"], item["amount"],
                     item["category"], item["description"])
                    for item in items
                ],
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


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
    # Collapse the two housing labels for training without changing the CSV.
    expenses["category"] = expenses["category"].map(map_category)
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
        st.session_state["items"] = load_items(st.session_state["user"]["id"])
    return st.session_state["items"]


def render_sidebar(st):
    st.sidebar.divider()
    st.sidebar.caption("Smart Expense Tracker v2")
    st.sidebar.caption("Python • Streamlit • MySQL • Pandas • ML")
