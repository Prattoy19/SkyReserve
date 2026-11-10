from pathlib import Path
import pandas as pd
import joblib
from tensorflow import keras


print()
print("=" * 65)
print("       SKYRESERVE AI - SMART DISCOUNT ENGINE")
print("=" * 65)


# ---------------------------------------------------------
# 1. Load the trained AI model and scaler
# ---------------------------------------------------------

print()
print("Loading trained AI model...")

AI_DIR = Path(__file__).resolve().parent

model = keras.models.load_model(
    AI_DIR / "skyreserve_neural_network.keras"
)

scaler = joblib.load(
    AI_DIR / "skyreserve_scaler.joblib"
)

print("AI model loaded successfully!")
print("Scaler loaded successfully!")


# ---------------------------------------------------------
# 2. Define the passenger information
# ---------------------------------------------------------

print()
print("-" * 65)
print("ENTER PASSENGER INFORMATION")
print("-" * 65)

previous_bookings = int(
    input("Number of previous bookings: ")
)

searches_last_30_days = int(
    input("Searches in the last 30 days: ")
)

days_before_departure = int(
    input("Days before departure: ")
)

base_fare = float(
    input("Original ticket price: ")
)

route_popularity = float(
    input("Route popularity (0 to 1): ")
)

previous_offer_acceptance_rate = float(
    input("Previous offer acceptance rate (0 to 1): ")
)


# ---------------------------------------------------------
# 3. Define discount options
# ---------------------------------------------------------

discount_options = [0, 5, 10, 15, 20]

results = []


# ---------------------------------------------------------
# 4. Predict booking probability for each discount
# ---------------------------------------------------------

print()
print("Analyzing discount options...")

for discount in discount_options:

    passenger_data = pd.DataFrame([{
        "previous_bookings": previous_bookings,
        "searches_last_30_days": searches_last_30_days,
        "days_before_departure": days_before_departure,
        "base_fare": base_fare,
        "route_popularity": route_popularity,
        "previous_offer_acceptance_rate":
            previous_offer_acceptance_rate,
        "discount_percent": discount
    }])

    # Use exactly the same feature order as training.
    passenger_data = passenger_data[[
        "previous_bookings",
        "searches_last_30_days",
        "days_before_departure",
        "base_fare",
        "route_popularity",
        "previous_offer_acceptance_rate",
        "discount_percent"
    ]]

    # Apply the scaler saved during training.
    passenger_scaled = scaler.transform(
        passenger_data
    )

    # Predict the probability of booking.
    probability = float(
        model.predict(
            passenger_scaled,
            verbose=0
        )[0][0]
    )

    # Calculate the ticket price after discount.
    discounted_fare = base_fare * (
        1 - discount / 100
    )

    # Estimate revenue for this offer.
    expected_revenue = (
        discounted_fare * probability
    )

    results.append({
        "Discount (%)": discount,
        "Ticket Price": discounted_fare,
        "Booking Probability (%)": probability * 100,
        "Expected Revenue": expected_revenue
    })


# ---------------------------------------------------------
# 5. Display the comparison
# ---------------------------------------------------------

results_df = pd.DataFrame(results)

print()
print("=" * 90)
print("DISCOUNT COMPARISON RESULTS")
print("=" * 90)

print(
    results_df.to_string(
        index=False,
        formatters={
            "Ticket Price": "{:.2f}".format,
            "Booking Probability (%)": "{:.2f}%".format,
            "Expected Revenue": "{:.2f}".format
        }
    )
)


# ---------------------------------------------------------
# 6. Find the discount with the highest expected revenue
# ---------------------------------------------------------

best_index = results_df["Expected Revenue"].idxmax()

best_option = results_df.loc[best_index]

print()
print("=" * 65)
print("       AI DISCOUNT RECOMMENDATION")
print("=" * 65)

print(
    f"Recommended discount: "
    f"{int(best_option['Discount (%)'])}%"
)

print(
    f"Ticket price after discount: "
    f"{best_option['Ticket Price']:.2f}"
)

print(
    f"Predicted booking probability: "
    f"{best_option['Booking Probability (%)']:.2f}%"
)

print(
    f"Expected revenue per offer: "
    f"{best_option['Expected Revenue']:.2f}"
)

print()
print("Note: This is an educational prediction")
print("based on simulated passenger data.")
print("Actual customer behavior may differ.")

print()
print("=" * 65)
print("       DISCOUNT ANALYSIS COMPLETED")
print("=" * 65)
