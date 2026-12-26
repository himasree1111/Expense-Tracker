# Smart Expense Tracker

A Streamlit expense tracker with a dashboard, expense entry, search, budget checks, and Logistic Regression category suggestions. Decision Tree and Random Forest models are evaluated separately.

## Run the app

```bash
streamlit run exp_tracker.py
```

Streamlit provides the page navigation automatically. The app is organized into these pages:

- Dashboard
- Add Expense
- View Expenses
- Search Expenses
- Budget Limits

## MySQL and accounts

The app requires a local MySQL server and a database created before first run.
For example, in a MySQL client:

```sql
CREATE DATABASE expense_tracker CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Create `.streamlit/secrets.toml` in the project directory with your local MySQL
connection settings (replace the example values):

```toml
[mysql]
host = "127.0.0.1"
port = 3306
user = "your_mysql_user"
password = "your_mysql_password"
database = "expense_tracker"

```

Keep this secrets file private; it is excluded from Git. Install dependencies
and start the app:

```bash
pip install -r requirements.txt
streamlit run exp_tracker.py
```

On first run, the app creates its `users`, `expenses`, and `passkeys` tables.
Existing passkey tables are upgraded automatically for compatibility. Use
**Create account** to register with your name, email, and password, then log in.
Passwords are stored as salted hashes, and each account can read and change
only its own expenses. No sample transactions are imported; each new account
starts with an empty expense list. The old `expenses.json` file is no longer
used.

After signing in, choose **Add a passkey** in the sidebar. Passkeys are stored
with their owning account in the `passkeys` table. You can sign in with a
passkey from the login tab; entering the account email narrows the prompt to
that account. The site must be served from the configured WebAuthn origin
(HTTPS in production; localhost is allowed for local development). For a
deployed site, add this to `.streamlit/secrets.toml`, matching the exact URL
origin users visit:

```toml
[passkeys]
rp_id = "expenses.example.com"
origin = "https://expenses.example.com"
rp_name = "Smart Expense Tracker"
```

The default settings are `rp_id = "localhost"` and
`origin = "http://localhost:8501"`.

## Spending assistant (Gemini API)

Install the added dependency with `pip install -r requirements.txt`, then create
a Gemini API key in Google AI Studio and add it to `.streamlit/secrets.toml`
(keep this file private):

```toml
[gemini]
api_key = "your-gemini-api-key"
model = "gemini-2.5-flash"
```

The dashboard's **Ask your spending assistant** panel sends the question and
monthly category totals for the signed-in user's expenses to the Gemini API.
It does not send transaction descriptions. API usage may incur charges according
to your account's current pricing and limits.

## Category model comparison

The app and evaluation script use seven categories: Entertainment, Food & Drink,
Health & Fitness, Housing & Utilities, Salary, Shopping, and Travel. The source
labels Rent and Utilities are grouped as Housing & Utilities for model training
and dashboard totals; original transaction records and the CSV remain unchanged.

Run the Logistic Regression, Decision Tree, and Random Forest comparison with:

```bash
python train_eval.py
```

The evaluation keeps rows labelled Salary as Salary even though the current CSV
marks 146 of them as expenses. The script reports this data limitation alongside
the model metrics.
