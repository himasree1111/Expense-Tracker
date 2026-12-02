"""Shared expense-category taxonomy and source-label mapping."""

CATS = [
    "Entertainment",
    "Food & Drink",
    "Health & Fitness",
    "Housing & Utilities",
    "Salary",
    "Shopping",
    "Travel",
]

# Preserve original transaction labels in storage; apply this mapping only to
# model labels and derived reporting categories.
CATEGORY_MAPPING = {
    "Entertainment": "Entertainment",
    "Food & Drink": "Food & Drink",
    "Health & Fitness": "Health & Fitness",
    "Rent": "Housing & Utilities",
    "Utilities": "Housing & Utilities",
    "Salary": "Salary",
    "Shopping": "Shopping",
    "Travel": "Travel",
}


def map_category(category):
    """Map known source labels to the app's seven-category taxonomy."""
    return CATEGORY_MAPPING.get(category, category)
