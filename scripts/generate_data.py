"""
Script tạo dữ liệu huấn luyện cho Flight Price Prediction
Tạo file airlines_flights_data.csv với cấu trúc phù hợp với train.py
"""
import pandas as pd
import numpy as np
import random
from datetime import datetime, timedelta
from pathlib import Path

print("=" * 70)
print("GENERATING SYNTHETIC FLIGHT DATA")
print("=" * 70)
print()

# Seed for reproducibility
np.random.seed(42)
random.seed(42)

# ============================================================================
# CẤU HÌNH DỮ LIỆU
# ============================================================================
AIRLINES = [
    'IndiGo', 'Air India', 'SpiceJet', 'Vistara', 'AirAsia', 'GO_FIRST'
]

CITIES = {
    'Delhi': 'DEL',
    'Mumbai': 'BOM',
    'Bangalore': 'BLR',
    'Chennai': 'MAA',
    'Kolkata': 'CCU',
    'Hyderabad': 'HYD'
}
CITY_CODES = list(CITIES.values())
CITY_NAMES = list(CITIES.keys())

# ============================================================================
# TẠO DỮ LIỆU
# ============================================================================
n_samples = 3000
print(f"Generating {n_samples:,} flight records...")

data = {
    'index': list(range(n_samples)),
    'flight': [],
    'airline': [],
    'source_city': [],
    'destination_city': [],
    'departure_time': [],
    'arrival_time': [],
    'duration': [],
    'stops': [],
    'class': [],
    'price': [],
    'days_left': [],
}

flight_prefixes = {
    'IndiGo': '6E',
    'Air India': 'AI',
    'SpiceJet': 'SG',
    'Vistara': 'UK',
    'AirAsia': 'I5',
    'GO_FIRST': 'G8'
}

for i in range(n_samples):
    # Airline
    airline = random.choice(AIRLINES)
    prefix = flight_prefixes[airline]
    data['flight'].append(f"{prefix}-{random.randint(100, 9999)}")

    # Cities (source != destination)
    source_idx = random.randint(0, len(CITY_CODES) - 1)
    dest_idx = random.randint(0, len(CITY_CODES) - 1)
    while dest_idx == source_idx:
        dest_idx = random.randint(0, len(CITY_CODES) - 1)

    data['airline'].append(airline)
    data['source_city'].append(CITY_CODES[source_idx])
    data['destination_city'].append(CITY_CODES[dest_idx])

    # Departure time (random hour 0-23)
    dep_hour = random.randint(0, 23)
    dep_min = random.choice([0, 15, 30, 45])
    data['departure_time'].append(f"{dep_hour:02d}:{dep_min:02d}:00")

    # Duration (1h - 6h)
    duration_hours = random.uniform(1, 6)
    data['duration'].append(round(duration_hours, 2))

    # Arrival time (calculated)
    total_mins = dep_hour * 60 + dep_min + int(duration_hours * 60)
    arr_hour = (total_mins // 60) % 24
    arr_min = total_mins % 60
    data['arrival_time'].append(f"{arr_hour:02d}:{arr_min:02d}:00")

    # Stops
    data['stops'].append(random.choice(['non-stop', '1-stop', '2-stop']))

    # Class
    flight_class = random.choice(['Economy', 'Business'])
    data['class'].append(flight_class)

    # Days left (1-60)
    data['days_left'].append(random.randint(1, 60))

    # Price calculation
    base_price = 2500

    # Airline multipliers
    airline_mult = {
        'Vistara': 2.2, 'Air India': 1.8, 'IndiGo': 1.0,
        'SpiceJet': 0.9, 'AirAsia': 0.85, 'GO_FIRST': 0.8
    }[airline]

    # Distance-like price based on duration
    duration_price = duration_hours * 800

    # Class multiplier
    class_mult = 3.5 if flight_class == 'Business' else 1.0

    # Days left discount
    days_mult = 1.3 - (data['days_left'][-1] / 100)

    # Stops penalty
    stops_cost = {'non-stop': 0, '1-stop': 500, '2-stop': 1200}[data['stops'][-1]]

    # City pair premium
    route_premium = random.uniform(0.8, 1.3)

    price = (base_price + duration_price + stops_cost) * airline_mult * class_mult * days_mult * route_premium
    price = max(1500, min(85000, round(price, -1)))
    data['price'].append(int(price))

df = pd.DataFrame(data)

# ============================================================================
# LƯU DỮ LIỆU
# ============================================================================
data_dir = Path(__file__).parent.parent / "data"
data_dir.mkdir(exist_ok=True)

output_path = data_dir / "airlines_flights_data.csv"
df.to_csv(output_path, index=False)

print(f"✅ Saved: {output_path}")
print(f"   Records: {len(df):,}")
print(f"   Columns: {df.columns.tolist()}")
print()
print("Sample data:")
print(df.head(3).to_string())
print()
print("=" * 70)
print("DATA GENERATION COMPLETE!")
print("=" * 70)
print()
print("Next step: Run the training script:")
print("   cd scripts && python train.py")
print()
