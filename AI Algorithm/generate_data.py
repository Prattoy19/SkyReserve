from pathlib import Path
import numpy as np
import pandas as pd


# ---------------------------------------------------------
# SkyReserve AI Smart Discount Engine
# Simulated Passenger Data Generator
# ---------------------------------------------------------

# Make the random results reproducible.
# This means we can generate the same dataset again later.
np.random.seed(42)


# Number of fictional passenger-offer records
N_RECORDS = 5000


# ---------------------------------------------------------
# Generate fictional passenger/travel information
# ---------------------------------------------------------

data = pd.DataFrame({

    # Passenger IDs: P00001, P00002, etc.
    "passenger_id": [
        f"P{i:05d}" for i in range(1, N_RECORDS + 1)
    ],

    # Number of previous bookings
    "previous_bookings": np.random.poisson(
        lam=3,
        size=N_RECORDS
    ).clip(0, 20),

    # Number of flight searches during the last 30 days
    "searches_last_30_days": np.random.poisson(
        lam=5,
        size=N_RECORDS
    ).clip(0, 30),

    # Number of days between booking/offer and departure
    "days_before_departure": np.random.randint(
        1,
        91,
        size=N_RECORDS
    ),

    # Base ticket price
    "base_fare": np.round(
        np.random.uniform(
            80,
            800,
            size=N_RECORDS
        ),
        2
    ),

    # How popular the selected route is.
    # 0 = low popularity
    # 1 = high popularity
    "route_popularity": np.random.uniform(
        0,
        1,
        size=N_RECORDS
    ).round(3),

    # Historical rate at which this passenger accepted offers
    "previous_offer_acceptance_rate": np.random.uniform(
        0,
        1,
        size=N_RECORDS
    ).round(3),

    # Discount offered to the passenger
    "discount_percent": np.random.choice(
        [0, 5, 10, 15, 20],
        size=N_RECORDS,
        p=[0.20, 0.25, 0.25, 0.20, 0.10]
    )
})


# ---------------------------------------------------------
# Create a fictional booking behavior pattern
# ---------------------------------------------------------
#
# IMPORTANT:
# These rules are only used to CREATE our simulated data.
#
# Later, the AI will NOT be given these rules.
# Instead, it will try to learn the patterns from the data.
# ---------------------------------------------------------

booking_score = (
    -1.0
    + 0.045 * data["previous_bookings"]
    + 0.075 * data["searches_last_30_days"]
    + 0.65 * data["previous_offer_acceptance_rate"]
    + 0.45 * data["route_popularity"]
    + 0.035 * data["discount_percent"]
    - 0.008 * data["days_before_departure"]
)


# Convert the score into a probability from 0 to 1
booking_probability = 1 / (
    1 + np.exp(-booking_score)
)


# Randomly determine whether the passenger booked.
#
# 1 = passenger booked
# 0 = passenger did not book
data["booked_after_offer"] = (
    np.random.random(N_RECORDS)
    < booking_probability
).astype(int)


# ---------------------------------------------------------
# Save the dataset
# ---------------------------------------------------------

AI_DIR = Path(__file__).resolve().parent
output_file = AI_DIR / "simulated_passenger_data.csv"

data.to_csv(
    output_file,
    index=False
)


# ---------------------------------------------------------
# Display information in the terminal
# ---------------------------------------------------------

print()
print("=" * 55)
print("SkyReserve AI - Simulated Data Generator")
print("=" * 55)

print()
print(f"Records created: {len(data)}")
print(f"Saved to: {output_file}")

print()
print("First 10 records:")
print(data.head(10).to_string(index=False))

print()
print("Booking outcome counts:")

print(
    data["booked_after_offer"]
    .value_counts()
    .rename(
        index={
            0: "Did not book",
            1: "Booked"
        }
    )
    .to_string()
)

print()
print("Average booking rate:")

print(
    f"{data['booked_after_offer'].mean():.1%}"
)

print()
print("Dataset generation completed successfully!")
print("=" * 55)
