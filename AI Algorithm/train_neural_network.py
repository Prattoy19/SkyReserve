from pathlib import Path
import pandas as pd
import joblib

from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from tensorflow import keras
from tensorflow.keras import layers
from tensorflow.keras.callbacks import EarlyStopping


print()
print("=" * 60)
print("SKYRESERVE AI - NEURAL NETWORK")
print("=" * 60)


# ---------------------------------------------------------
# 1. Load our passenger data
# ---------------------------------------------------------

AI_DIR = Path(__file__).resolve().parent
data = pd.read_csv(AI_DIR / "simulated_passenger_data.csv")

print()
print(f"Loaded {len(data)} passenger-offer records.")


# ---------------------------------------------------------
# 2. Select the information the AI will learn from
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
y = data["booked_after_offer"]


# ---------------------------------------------------------
# 3. Split the data into training and testing sets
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
# 4. Scale the numbers
# ---------------------------------------------------------

scaler = StandardScaler()

X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)


# ---------------------------------------------------------
# 5. Build the neural network
# ---------------------------------------------------------

model = keras.Sequential([
    layers.Input(shape=(len(features),)),
    layers.Dense(32, activation="relu"),
    layers.Dense(16, activation="relu"),
    layers.Dense(1, activation="sigmoid")
])


# ---------------------------------------------------------
# 6. Configure how the neural network learns
# ---------------------------------------------------------

model.compile(
    optimizer="adam",
    loss="binary_crossentropy",
    metrics=["accuracy"]
)


# ---------------------------------------------------------
# 7. Show the neural network structure
# ---------------------------------------------------------

print()
print("Neural network structure:")
model.summary()


# ---------------------------------------------------------
# 8. Train the neural network
# ---------------------------------------------------------

print()
print("Training Neural Network...")

early_stopping = EarlyStopping(
    monitor="val_loss",
    patience=5,
    restore_best_weights=True
)

model.fit(
    X_train_scaled,
    y_train,
    epochs=50,
    batch_size=32,
    validation_split=0.20,
    callbacks=[early_stopping],
    verbose=1
)

print()
print("Training completed!")


# ---------------------------------------------------------
# 9. Make predictions on the test data
# ---------------------------------------------------------

probabilities = model.predict(
    X_test_scaled,
    verbose=0
).flatten()

y_pred = (probabilities >= 0.5).astype(int)


# ---------------------------------------------------------
# 10. Evaluate the model
# ---------------------------------------------------------

accuracy = accuracy_score(
    y_test,
    y_pred
)

print()
print(f"Neural Network accuracy: {accuracy:.2%}")

print()
print("Classification report:")

print(
    classification_report(
        y_test,
        y_pred,
        zero_division=0
    )
)


# ---------------------------------------------------------
# 11. Save the trained AI model and scaler
# ---------------------------------------------------------

print()
print("Saving AI model and scaler...")

model.save(AI_DIR / "skyreserve_neural_network.keras")

joblib.dump(
    scaler,
    AI_DIR / "skyreserve_scaler.joblib"
)

print()
print("AI model saved successfully!")
print("Scaler saved successfully!")


# ---------------------------------------------------------
# 12. Finish
# ---------------------------------------------------------

print()
print("=" * 60)
print("NEURAL NETWORK TEST COMPLETED")
print("=" * 60)
