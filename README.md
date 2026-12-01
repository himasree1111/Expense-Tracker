# Smart Expense Tracker

A Streamlit expense tracker with a dashboard, expense entry, search, budget checks, and Decision Tree category prediction.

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
