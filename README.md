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

Expenses are stored in `expenses.json`.

On the first run, expense transactions from `Personal_Finance_Dataset.csv` are
loaded as starter data; rows marked as income are excluded. The CSV columns are
mapped to the app's date, description, category, and amount fields. After an
expense is added or deleted, the updated transactions are saved to
`expenses.json`, which becomes the app's data source on later runs.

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
