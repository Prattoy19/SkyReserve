
from pathlib import Path

import joblib
import pandas as pd
from tensorflow import keras


# Find the existing AI project files.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
AI_PROJECT_DIR = PROJECT_ROOT / "AI Algorithm"

MODEL_PATH = (
    AI_PROJECT_DIR / "skyreserve_neural_network.keras"
)

SCALER_PATH = (
    AI_PROJECT_DIR / "skyreserve_scaler.joblib"
)

FEATURE_NAMES = [
    "previous_bookings",
    "searches_last_30_days",
    "days_before_departure",
    "base_fare",
    "route_popularity",
    "previous_offer_acceptance_rate",
    "discount_percent",
]

DISCOUNT_OPTIONS = [0, 5, 10, 15, 20]


def recommend_discount(
    previous_bookings,
    searches_last_30_days,
    days_before_departure,
    base_fare,
    route_popularity,
    previous_offer_acceptance_rate,
):
    """Recommend a discount using the trained educational AI model."""

    # Validate the input values.
    if previous_bookings < 0:
        raise ValueError("previous_bookings cannot be negative")

    if searches_last_30_days < 0:
        raise ValueError("searches_last_30_days cannot be negative")

    if days_before_departure < 0:
        raise ValueError("days_before_departure cannot be negative")

    if base_fare <= 0:
        raise ValueError("base_fare must be greater than zero")

    if not 0 <= route_popularity <= 1:
        raise ValueError("route_popularity must be between 0 and 1")

    if not 0 <= previous_offer_acceptance_rate <= 1:
        raise ValueError(
            "previous_offer_acceptance_rate must be between 0 and 1"
        )

    # Load the trained model and scaler once.
    model = keras.models.load_model(MODEL_PATH)
    scaler = joblib.load(SCALER_PATH)

    results = []

    for discount in DISCOUNT_OPTIONS:
        passenger_data = pd.DataFrame(
            [[
                previous_bookings,
                searches_last_30_days,
                days_before_departure,
                base_fare,
                route_popularity,
                previous_offer_acceptance_rate,
                discount,
            ]],
            columns=FEATURE_NAMES,
        )

        scaled_data = scaler.transform(passenger_data)

        probability = float(
            model.predict(scaled_data, verbose=0)[0][0]
        )

        discounted_fare = base_fare * (1 - discount / 100)
        expected_revenue = discounted_fare * probability

        results.append({
            "discount_percent": discount,
            "ticket_price": round(discounted_fare, 2),
            "booking_probability": round(probability, 6),
            "expected_revenue": round(expected_revenue, 2),
        })

    best_option = max(
        results,
        key=lambda item: item["expected_revenue"],
    )

    return {
        "recommended_discount_percent": best_option["discount_percent"],
        "recommended_ticket_price": best_option["ticket_price"],
        "predicted_booking_probability": best_option["booking_probability"],
        "expected_revenue": best_option["expected_revenue"],
        "options": results,
        "educational_model": True,
    }

