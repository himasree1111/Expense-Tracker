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

On first run, the app creates its `users` and `expenses` tables. Use **Create
account** to register with your name, email, and password, then log in.
Passwords are stored as salted hashes, and each account can read and change
only its own expenses. No sample transactions are imported; each new account
starts with an empty expense list. The old `expenses.json` file is no longer
used.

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
