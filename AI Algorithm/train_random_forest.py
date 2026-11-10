from pathlib import Path
import pandas as pd

from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report


# ---------------------------------------------------------
# SkyReserve AI Smart Discount Engine
# Random Forest Model
# ---------------------------------------------------------

print()
print("=" * 60)
print("SKYRESERVE AI - RANDOM FOREST")
print("=" * 60)


# ---------------------------------------------------------
# 1. Load the dataset
# ---------------------------------------------------------

AI_DIR = Path(__file__).resolve().parent
data = pd.read_csv(AI_DIR / "simulated_passenger_data.csv")

print()
print(f"Loaded {len(data)} passenger-offer records.")


# ---------------------------------------------------------
# 2. Select the features
# ---------------------------------------------------------
#
# These are the pieces of information the AI can use
# to make its prediction.
# ---------------------------------------------------------

features = [
    "previous_bookings",
    "searches_last_30_days",
    "days_before_departure",
    "base_fare",
    "route_popularity",
    "previous_offer_acceptance_rate",
    "discount_percent"
]

X = data[features]


# ---------------------------------------------------------
# 3. Select the target
# ---------------------------------------------------------
#
# This is what we want the AI to predict.
#
# 0 = Did not book
# 1 = Booked
# ---------------------------------------------------------

y = data["booked_after_offer"]


# ---------------------------------------------------------
# 4. Split the data
# ---------------------------------------------------------
#
# 80% -> training
# 20% -> testing
#
# The model will NEVER see the test records during training.
# ---------------------------------------------------------

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)

print()
print(f"Training records: {len(X_train)}")
print(f"Testing records:  {len(X_test)}")


# ---------------------------------------------------------
# 5. Create the Random Forest
# ---------------------------------------------------------

model = RandomForestClassifier(
    n_estimators=200,
    random_state=42,
    n_jobs=-1
)


# ---------------------------------------------------------
# 6. Train the model
# ---------------------------------------------------------

print()
print("Training Random Forest...")

model.fit(X_train, y_train)

print("Training completed!")


# ---------------------------------------------------------
# 7. Make predictions on unseen data
# ---------------------------------------------------------

y_pred = model.predict(X_test)


# ---------------------------------------------------------
# 8. Measure accuracy
# ---------------------------------------------------------

accuracy = accuracy_score(
    y_test,
    y_pred
)

print()
print(f"Model accuracy: {accuracy:.2%}")


# ---------------------------------------------------------
# 9. Detailed evaluation
# ---------------------------------------------------------

print()
print("Classification report:")
print(
    classification_report(
        y_test,
        y_pred
    )
)


# ---------------------------------------------------------
# 10. Feature importance
# ---------------------------------------------------------
#
# Random Forest can tell us which features were most useful
# for making predictions.
# ---------------------------------------------------------

importance = pd.Series(
    model.feature_importances_,
    index=features
).sort_values(ascending=False)

print()
print("Feature importance:")

for feature, value in importance.items():
    print(f"{feature:35} {value:.3f}")


print()
print("=" * 60)
print("RANDOM FOREST TEST COMPLETED")
print("=" * 60)
