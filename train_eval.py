"""Compare category models on Personal_Finance_Dataset.csv.

Put this file next to tracker_core.py and the CSV, then run:
    python train_eval.py
"""
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

CSV_FILE = "Personal_Finance_Dataset.csv"
RANDOM_STATE = 42


def load_data():
    df = pd.read_csv(CSV_FILE)
    df = df[df["Type"].astype("string").str.strip().str.casefold() == "expense"].copy()
    df["date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["amount"] = pd.to_numeric(df["Amount"], errors="coerce")
    df["description"] = df["Transaction Description"].fillna("").astype(str).str.strip()
    df["category"] = df["Category"].fillna("").astype(str).str.strip()
    df = df.dropna(subset=["date", "amount"])
    df = df[df["description"].ne("") & df["category"].ne("")].copy()
    df["weekend"] = df["date"].dt.weekday.ge(5).astype(int)
    return df[["description", "amount", "weekend"]], df["category"]


def make_preprocess():
    # Same features as tracker_core.py
    return ColumnTransformer([
        ("description", TfidfVectorizer(ngram_range=(1, 2), min_df=1), "description"),
        ("numeric", StandardScaler(), ["amount", "weekend"]),
    ])


def main():
    X, y = load_data()
    print(f"Rows: {len(X)} | Categories: {y.nunique()}")
    print(y.value_counts().to_string(), "\n")

    # Stratify only if every category has at least 2 rows
    stratify = y if y.value_counts().min() >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE, stratify=stratify
    )

    models = {
        "Logistic Regression (current)": LogisticRegression(
            max_iter=1000, class_weight="balanced"),
        "Decision Tree (entropy)": DecisionTreeClassifier(
            criterion="entropy", random_state=RANDOM_STATE),
        "Random Forest (200 trees)": RandomForestClassifier(
            n_estimators=200, random_state=RANDOM_STATE, n_jobs=-1),
    }

    results = {}
    for name, clf in models.items():
        pipe = Pipeline([("features", make_preprocess()), ("classifier", clf)])
        pipe.fit(X_train, y_train)
        pred = pipe.predict(X_test)
        results[name] = (
            accuracy_score(y_test, pred),
            f1_score(y_test, pred, average="macro", zero_division=0),
        )
        print(f"=== {name} ===")
        print(classification_report(y_test, pred, zero_division=0))

    print("SUMMARY (test set)")
    print(f"{'Model':35s} {'Accuracy':>9s} {'Macro-F1':>9s}")
    for name, (acc, f1) in results.items():
        print(f"{name:35s} {acc:9.3f} {f1:9.3f}")


if __name__ == "__main__":
    main()