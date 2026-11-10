import pandas as pd

results = pd.DataFrame({
    "Model": [
        "Random Forest",
        "Neural Network (30 epochs)",
        "Neural Network (Early Stopping)"
    ],
    "Test Accuracy (%)": [
        57.80,
        60.60,
        57.70
    ]
})

results = results.sort_values(
    by="Test Accuracy (%)",
    ascending=False
)

print()
print("=" * 55)
print("SKYRESERVE AI - MODEL COMPARISON")
print("=" * 55)
print()
print(results.to_string(index=False))
print()
print("Best observed accuracy:")
print(
    f"{results.iloc[0]['Model']}: "
    f"{results.iloc[0]['Test Accuracy (%)']:.2f}%"
)
print()
print("Note: These are results from individual experiments.")
print("Further validation is needed before choosing a model.")