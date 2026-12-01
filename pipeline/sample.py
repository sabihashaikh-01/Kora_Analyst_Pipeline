"""Generates an intentionally messy dataset to demo the pipeline."""
import numpy as np
import pandas as pd


def make_messy_sample(n=600, seed=7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cities = {"Mumbai": (19.07, 72.87), "Delhi": (28.61, 77.21), "Hyderabad": (17.38, 78.48),
              "Bengaluru": (12.97, 77.59), "Chennai": (13.08, 80.27)}
    city = rng.choice(list(cities), n)
    region = np.array([{"Mumbai": "West", "Delhi": "North", "Hyderabad": "South",
                        "Bengaluru": "South", "Chennai": "South"}[c] for c in city])
    category = rng.choice(["Electronics", "Furniture", "Clothing", "Grocery"], n, p=[.3, .2, .3, .2])
    base = {"Electronics": 28000, "Furniture": 14000, "Clothing": 2200, "Grocery": 650}   # in ₹
    price = np.array([base[c] for c in category]) * rng.uniform(0.7, 1.4, n)
    qty = rng.integers(1, 8, n)
    disc = rng.choice([0, 5, 10, 15, 20], n)
    dates = pd.Timestamp("2023-01-01") + pd.to_timedelta(rng.integers(0, 700, n), unit="D")
    growth = 1 + (dates - dates.min()).days / 700 * 0.6
    revenue = price * qty * (1 - disc / 100) * growth
    age = rng.normal(36, 11, n).round()
    age[rng.choice(n, 4, replace=False)] = [150, 210, -5, 99]
    rating = np.clip((3 + (price < 200) * 0.6 + rng.normal(0, 1, n)).round(), 1, 5)

    fmts = ["%Y-%m-%d", "%d/%m/%Y", "%b %d, %Y"]
    date_str = [d.strftime(fmts[i % 3]) for i, d in enumerate(dates)]
    df = pd.DataFrame({
        "Order ID": [f"ORD-{1000 + i}" for i in range(n)],
        " Order Date ": date_str,
        "Customer Name": [f"Customer {i % 220}" for i in range(n)],
        "Region": [r if i % 7 else r.upper() for i, r in enumerate(region)],
        "Product Category": [c if i % 9 else c.lower() + " " for i, c in enumerate(category)],
        "Unit Price": [f"Rs. {p:,.2f}" if i % 5 == 0 else f"₹{p:,.2f}" for i, p in enumerate(price)],
        "Quantity": qty.astype(float),
        "Discount %": [f"{d}%" for d in disc],
        "Revenue": revenue.round(2),
        "Customer Age": age,
        "Rating": rating,
        "Is Member": rng.choice(["Yes", "No", "yes", "N"], n),
        "City": city,
        "Latitude": [cities[c][0] for c in city],
        "Longitude": [cities[c][1] for c in city],
        "Notes": [""] * n,
    })
    for col, frac, tok in [("Customer Age", .06, np.nan), ("Rating", .05, "N/A"), ("Region", .03, "-"),
                           ("Revenue", .02, np.nan), (" Order Date ", .01, "null")]:
        idx = rng.choice(n, int(n * frac), replace=False)
        df[col] = df[col].astype(object)
        df.loc[idx, col] = tok
    df = pd.concat([df, df.sample(18, random_state=1)], ignore_index=True)   # duplicates
    return df.sample(frac=1, random_state=3).reset_index(drop=True)
