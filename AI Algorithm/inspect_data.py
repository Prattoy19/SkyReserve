from pathlib import Path
import pandas as pd


# ---------------------------------------------------------
# SkyReserve AI Smart Discount Engine
# Dataset Inspection
# ---------------------------------------------------------

# Load our simulated dataset
AI_DIR = Path(__file__).resolve().parent
data = pd.read_csv(AI_DIR / "simulated_passenger_data.csv")


# ---------------------------------------------------------
# 1. Basic information
# ---------------------------------------------------------

print()
print("=" * 60)
print("SKYRESERVE AI - DATASET INSPECTION")
print("=" * 60)

print()
print("Number of records:")
print(len(data))

print()
print("Number of columns:")
print(len(data.columns))

print()
print("Column names:")
print(list(data.columns))


# ---------------------------------------------------------
# 2. Show the first records
# ---------------------------------------------------------

print()
print("First 5 records:")
print(data.head().to_string(index=False))


# ---------------------------------------------------------
# 3. Check for missing values
# ---------------------------------------------------------

print()
print("Missing values:")
print(data.isnull().sum().to_string())


# ---------------------------------------------------------
# 4. Basic statistics
# ---------------------------------------------------------

print()
print("Basic numerical statistics:")
print(data.describe().round(2).to_string())


# ---------------------------------------------------------
# 5. Number of passengers receiving each discount
# ---------------------------------------------------------

print()
print("Number of passengers by discount:")

discount_counts = (
    data["discount_percent"]
    .value_counts()
    .sort_index()
)

print(discount_counts.to_string())


# ---------------------------------------------------------
# 6. Booking rate for each discount
# ---------------------------------------------------------

print()
print("Booking rate by discount:")

booking_by_discount = (
    data.groupby("discount_percent")["booked_after_offer"]
    .agg(["count", "mean"])
)

booking_by_discount["mean"] = (
    booking_by_discount["mean"] * 100
)

booking_by_discount = booking_by_discount.rename(
    columns={
        "count": "number_of_records",
        "mean": "booking_rate_percent"
    }
)

print(
    booking_by_discount.round(2).to_string()
)


# ---------------------------------------------------------
# 7. Overall booking rate
# ---------------------------------------------------------

overall_booking_rate = (
    data["booked_after_offer"].mean() * 100
)

print()
print(
    f"Overall booking rate: {overall_booking_rate:.2f}%"
)


# ---------------------------------------------------------
# Finished
# ---------------------------------------------------------

print()
print("=" * 60)
print("DATASET INSPECTION COMPLETED")
print("=" * 60)
