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


def _passkey_settings():
    import streamlit as st

    try:
        config = st.secrets.get("passkeys", {})
    except (FileNotFoundError, AttributeError):
        config = {}
    rp_id = config.get("rp_id", "localhost")
    origin = config.get("origin", "http://localhost:8501")
    rp_name = config.get("rp_name", "Smart Expense Tracker")
    return rp_id, origin, rp_name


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
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS passkeys (
                credential_id VARCHAR(1024) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
                user_id BIGINT UNSIGNED NOT NULL,
                public_key TEXT CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
                sign_count BIGINT UNSIGNED NOT NULL DEFAULT 0,
                transports VARCHAR(255) NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_passkeys_user FOREIGN KEY (user_id)
                    REFERENCES users(id) ON DELETE CASCADE
            ) ENGINE=InnoDB
        """)
        cursor.execute("SHOW COLUMNS FROM passkeys LIKE 'transports'")
        transports_column = cursor.fetchone()
        if transports_column and transports_column[1].lower() == "json":
            cursor.execute(
                "ALTER TABLE passkeys MODIFY transports VARCHAR(255) NULL"
            )
        cursor.execute("SHOW FULL COLUMNS FROM passkeys LIKE 'credential_id'")
        credential_id_column = cursor.fetchone()
        if credential_id_column and credential_id_column[2] != "ascii_bin":
            cursor.execute(
                "ALTER TABLE passkeys MODIFY credential_id "
                "VARCHAR(1024) CHARACTER SET ascii COLLATE ascii_bin NOT NULL"
            )
        cursor.execute("SHOW FULL COLUMNS FROM passkeys LIKE 'public_key'")
        public_key_column = cursor.fetchone()
        if public_key_column and public_key_column[2] != "ascii_bin":
            cursor.execute(
                "ALTER TABLE passkeys MODIFY public_key "
                "TEXT CHARACTER SET ascii COLLATE ascii_bin NOT NULL"
            )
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


def _user_by_email(email):
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT id, full_name, email FROM users WHERE email = %s", (email.strip().lower(),))
        row = cursor.fetchone()
        return {"id": row[0], "name": row[1], "email": row[2]} if row else None
    finally:
        connection.close()


def _passkey_credentials(user_id):
    from webauthn.helpers import base64url_to_bytes

    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT credential_id FROM passkeys WHERE user_id = %s", (user_id,))
        return [base64url_to_bytes(row[0]) for row in cursor.fetchall()]
    finally:
        connection.close()


def _credential_for_id(credential_id):
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT user_id, public_key, sign_count FROM passkeys WHERE credential_id = %s",
            (credential_id,),
        )
        row = cursor.fetchone()
        return row
    finally:
        connection.close()


def _user_for_id(user_id):
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT id, full_name, email FROM users WHERE id = %s", (user_id,))
        row = cursor.fetchone()
        return {"id": row[0], "name": row[1], "email": row[2]} if row else None
    finally:
        connection.close()


def _start_registration(user):
    from webauthn import generate_registration_options
    from webauthn.helpers import options_to_json
    from webauthn.helpers.structs import (
        AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
        ResidentKeyRequirement, UserVerificationRequirement,
    )

    rp_id, _, rp_name = _passkey_settings()
    options = generate_registration_options(
        rp_id=rp_id,
        rp_name=rp_name,
        user_id=str(user["id"]).encode(),
        user_name=user["email"],
        user_display_name=user["name"],
        exclude_credentials=[PublicKeyCredentialDescriptor(id=credential_id)
                             for credential_id in _passkey_credentials(user["id"])],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    return options.challenge, options_to_json(options)


def _finish_registration(user, challenge, credential):
    import json
    from webauthn import verify_registration_response
    from webauthn.helpers import bytes_to_base64url
    rp_id, origin, _ = _passkey_settings()
    verification = verify_registration_response(
        credential=credential,
        expected_challenge=challenge,
        expected_origin=origin,
        expected_rp_id=rp_id,
        require_user_verification=False,
    )
    transports = json.dumps(credential.get("response", {}).get("transports", []))
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        public_key = bytes_to_base64url(verification.credential_public_key)
        cursor.execute("SHOW COLUMNS FROM passkeys LIKE 'credential_hash'")
        if cursor.fetchone():
            credential_hash = hashlib.sha256(
                credential["id"].encode("ascii")
            ).hexdigest()
            cursor.execute(
                "INSERT INTO passkeys "
                "(credential_hash, credential_id, user_id, public_key, sign_count, transports) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (credential_hash, credential["id"], user["id"], public_key,
                 verification.sign_count, transports),
            )
        else:
            cursor.execute(
                "INSERT INTO passkeys "
                "(credential_id, user_id, public_key, sign_count, transports) "
                "VALUES (%s, %s, %s, %s, %s)",
                (credential["id"], user["id"], public_key,
                 verification.sign_count, transports),
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _start_authentication(email=None):
    from webauthn import generate_authentication_options
    from webauthn.helpers import options_to_json
    from webauthn.helpers.structs import PublicKeyCredentialDescriptor

    rp_id, _, _ = _passkey_settings()
    user = _user_by_email(email) if email else None
    credentials = _passkey_credentials(user["id"]) if user else []
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=[PublicKeyCredentialDescriptor(id=item) for item in credentials] or None,
    )
    return options.challenge, options_to_json(options), user


def _finish_authentication(challenge, credential):
    from webauthn import verify_authentication_response
    from webauthn.helpers import base64url_to_bytes

    credential_id = credential["rawId"]
    record = _credential_for_id(credential_id)
    if not record:
        raise ValueError("That passkey is not registered here.")
    user_id, public_key, sign_count = record
    rp_id, origin, _ = _passkey_settings()
    verification = verify_authentication_response(
        credential=credential,
        expected_challenge=challenge,
        expected_origin=origin,
        expected_rp_id=rp_id,
        credential_public_key=base64url_to_bytes(public_key),
        credential_current_sign_count=sign_count,
        require_user_verification=False,
    )
    connection = _db_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("UPDATE passkeys SET sign_count = %s WHERE credential_id = %s",
                       (verification.new_sign_count, credential_id))
        connection.commit()
    finally:
        connection.close()
    return _user_for_id(user_id)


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
            st.markdown("**Or use a passkey**")
            passkey_email = st.text_input("Account email for passkey", key="passkey_login_email")
            if st.button("Continue with passkey", key="start_passkey_login"):
                try:
                    challenge, options, _ = _start_authentication(passkey_email)
                    st.session_state["passkey_pending"] = {
                        "operation": "authenticate", "challenge": challenge,
                        "options": options, "key": secrets.token_hex(8),
                    }
                except Exception as exc:
                    st.error(f"Could not start passkey sign-in: {exc}")
            pending = st.session_state.get("passkey_pending")
            if pending and pending["operation"] == "authenticate":
                from passkey_component import render_passkey
                result = render_passkey("Sign in with passkey", "authenticate",
                                        pending["options"], f"passkey_{pending['key']}")
                if getattr(result, "credential", None):
                    try:
                        user = _finish_authentication(pending["challenge"], result.credential)
                        st.session_state["passkey_pending"] = None
                        st.session_state["user"] = user
                        st.session_state.pop("items", None)
                        st.rerun()
                    except Exception as exc:
                        st.session_state["passkey_pending"] = None
                        st.error(f"Passkey sign-in failed: {exc}")
                elif getattr(result, "error", None):
                    st.session_state["passkey_pending"] = None
                    st.error(result.error)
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
    st.sidebar.divider()
    st.sidebar.subheader("Passkey")
    if st.sidebar.button("Add a passkey", key="start_passkey_registration"):
        try:
            challenge, options = _start_registration(st.session_state["user"])
            st.session_state["passkey_pending"] = {
                "operation": "register", "challenge": challenge,
                "options": options, "key": secrets.token_hex(8),
            }
        except Exception as exc:
            st.sidebar.error(f"Could not start passkey setup: {exc}")
    pending = st.session_state.get("passkey_pending")
    if pending and pending["operation"] == "register":
        from passkey_component import render_passkey
        result = render_passkey("Create passkey", "register", pending["options"],
                                f"passkey_{pending['key']}")
        if getattr(result, "credential", None):
            try:
                _finish_registration(st.session_state["user"], pending["challenge"], result.credential)
                st.session_state["passkey_pending"] = None
                st.sidebar.success("Passkey added. You can use it to sign in next time.")
            except Exception as exc:
                st.session_state["passkey_pending"] = None
                st.sidebar.error(f"Passkey setup failed: {exc}")
        elif getattr(result, "error", None):
            st.session_state["passkey_pending"] = None
            st.sidebar.error(result.error)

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
