"""Compare the existing Logistic Regression model with a Decision Tree.

Run from any directory with:
    python train_eval.py

All three models use the labelled expense rows in Personal_Finance_Dataset.csv and
the same held-out split. Preprocessing is part of each pipeline, so it is fit
only on the training data and cannot learn from the test set.
"""
from math import ceil
from pathlib import Path
from sklearn.dummy import DummyClassifier
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from categories import CATS, map_category


DATASET_FILE = Path(__file__).resolve().parent / "Personal_Finance_Dataset.csv"
RANDOM_STATE = 42
TEST_SIZE = 0.2


def load_data():
    """Load valid, labelled expense transactions and build model features."""
    dataset = pd.read_csv(DATASET_FILE)
    required_columns = {
        "Date",
        "Transaction Description",
        "Category",
        "Amount",
        "Type",
    }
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
    expenses["description"] = (
        expenses["Transaction Description"].fillna("").astype(str).str.strip()
    )
    expenses["category"] = expenses["Category"].fillna("").astype(str).str.strip()
    expenses = expenses.dropna(subset=["date", "amount"])
    expenses = expenses[
        expenses["description"].ne("") & expenses["category"].ne("")
    ].copy()
    if expenses.empty:
        raise ValueError("The dataset contains no valid labelled expense rows.")

    # Use the same existing model features: transaction text, amount, and weekend flag.
    expenses["weekend"] = expenses["date"].dt.weekday.ge(5).astype(int)
    features = expenses[["description", "amount", "weekend"]]
    labels = expenses["category"].map(map_category)
    return features, labels


def split_data(features, labels):
    """Use one shared stratified split when every class can fit both subsets."""
    class_count = labels.nunique()
    test_count = ceil(len(labels) * TEST_SIZE)
    train_count = len(labels) - test_count
    if (
        labels.value_counts().min() < 2
        or test_count < class_count
        or train_count < class_count
    ):
        raise ValueError(
            "A stratified 80:20 split is not possible with the current "
            "category counts. Add valid labelled rows before comparing models."
        )

    print("Train/test split: stratified (80:20)")

    return train_test_split(
        features,
        labels,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=labels,
    )


def make_preprocessor():
    """Create fit-on-training-data text and numeric feature transformations."""
    return ColumnTransformer(
        transformers=[
            (
                "description",
                TfidfVectorizer(ngram_range=(1, 2), min_df=1),
                "description",
            ),
            ("numeric", StandardScaler(), ["amount", "weekend"]),
        ]
    )


def build_models():
    """Return separate pipelines; the Decision Tree is an evaluation experiment."""
    return {
        "Logistic Regression (existing)": Pipeline(
            [
                ("features", make_preprocessor()),
                (
                    "classifier",
                    LogisticRegression(max_iter=1000, class_weight="balanced"),
                ),
            ]
        ),
        # This independent tree pipeline uses the same TF-IDF, amount, and
        # weekend features. It does not replace tracker_core.MODEL or its UI path.
        "Decision Tree (experiment)": Pipeline(
            [
                ("features", make_preprocessor()),
                (
                    "classifier",
                    DecisionTreeClassifier(
                        criterion="entropy",
                        random_state=RANDOM_STATE,
                        class_weight="balanced",
                    ),
                ),
            ]
        ),
        # Keep the Random Forest comparison that was already in this script.
        "Random Forest (existing experiment)": Pipeline(
            [
                ("features", make_preprocessor()),
                (
                    "classifier",
                    RandomForestClassifier(
                        n_estimators=200,
                        random_state=RANDOM_STATE,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
        "Baseline (most common)": Pipeline([
            ("features", make_preprocessor()),
            ("classifier", DummyClassifier(strategy="most_frequent")),
        ]),
    }


def evaluate_models():
    features, labels = load_data()
    X_train, X_test, y_train, y_test = split_data(features, labels)
    print(
        f"Dataset: {len(features)} labelled expenses | "
        f"{labels.nunique()} categories | {len(X_train)} train / {len(X_test)} test\n"
    )
    print("Categories: " + ", ".join(CATS))
    salary_rows = int(labels.eq("Salary").sum())
    print(
        "Limitation: "
        f"{salary_rows} rows labelled Salary are marked Type=Expense in the source CSV. "
        "They are retained as Salary for now; they are not reclassified or removed.\n"
    )

    summary = []
    for name, model in build_models().items():
        # Pipeline preprocessing is fit only on X_train, preventing test leakage.
        model.fit(X_train, y_train)
        predictions = model.predict(X_test)
        metrics = {
            "Model": name,
            "Accuracy": accuracy_score(y_test, predictions),
            "Precision (macro)": precision_score(
                y_test, predictions, average="macro", zero_division=0
            ),
            "Recall (macro)": recall_score(
                y_test, predictions, average="macro", zero_division=0
            ),
            "F1 (macro)": f1_score(
                y_test, predictions, average="macro", zero_division=0
            ),
        }
        summary.append(metrics)

        print(f"=== {name}: per-category report ===")
        print(classification_report(y_test, predictions, zero_division=0))

    report = pd.DataFrame(summary).set_index("Model")
    print("=== Model comparison (same held-out test set; macro averages) ===")
    print(report.to_string(float_format=lambda score: f"{score:.3f}"))
    return report


if __name__ == "__main__":
    evaluate_models()
