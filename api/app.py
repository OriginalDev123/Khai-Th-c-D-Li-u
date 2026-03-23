from fastapi import FastAPI, HTTPException, status, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import List, Optional, Dict, Any
from datetime import datetime
import random
import joblib
import pandas as pd
import numpy as np
import os
from pathlib import Path

from database import Database, get_database, FLIGHTS_COLLECTION, PREDICTIONS_COLLECTION, RISK_ZONES_COLLECTION, ZONE_ALERTS_COLLECTION
from model_loader import (
    load_all_models,
    load_model_robust,
    ModelLoadError,
    run_quick_check,
)
from models import (
    FlightCreate, FlightResponse, FlightStatistics,
    PredictionInput, PredictionRequest, PredictionResult, PredictionResponse, PredictionInDB,
    DelayPredictionRequest, DelayPredictionResult,
    SimplePredictionRequest, SimplePredictionResponse,
    HealthCheck,
    RiskZoneCreate, RiskZoneUpdate, RiskZoneResponse, RiskZoneBase,
    ZoneAlertCreate, ZoneAlertUpdate, ZoneAlertResponse, ZoneAlertBase,
    FlightZoneImpact, AffectedZone, BulkZoneImpactRequest, BulkZoneImpactResponse,
    ZoneStatistics, ZoneListResponse, AlertListResponse,
)

# Global variables to store ML models and encoders
ml_model = None
delay_model_data = None
label_encoders = None
MODEL_PATH = Path(__file__).parent / "flight_model.pkl"
DELAY_MODEL_PATH = Path(__file__).parent / "delay_model.pkl"
ENCODERS_PATH = Path(__file__).parent / "label_encoders.pkl"

# Initialize FastAPI app
app = FastAPI(
    title="Flight Price Prediction API",
    description="FastAPI backend for Indian Flight Price Prediction with MongoDB",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================================
# STARTUP & SHUTDOWN EVENTS
# ============================================================================

@app.on_event("startup")
async def startup_db_client():
    """Connect to MongoDB and load ML models on startup"""
    global ml_model, delay_model_data, label_encoders

    print("=" * 80)
    print("STARTING FASTAPI SERVER")
    print("=" * 80)

    # Connect to MongoDB
    await Database.connect_db()
    print("[OK] MongoDB connected!")

    # Load all models using robust loader
    try:
        models = load_all_models()
        ml_model = models.get("flight_model")
        label_encoders = models.get("label_encoders")
        delay_model_data = models.get("delay_model_data")

        if ml_model is not None:
            print(f"[OK] Price prediction model loaded from {models.get('flight_model_path')}")
            if hasattr(ml_model, 'n_estimators'):
                print(f"   - Model type: {type(ml_model).__name__}")
                print(f"   - n_estimators: {ml_model.n_estimators}")
                print(f"   - n_features: {ml_model.n_features_in_}")

        if label_encoders is not None:
            print(f"[OK] Label encoders loaded from {models.get('label_encoders_path')}")
            if isinstance(label_encoders, dict):
                print(f"   - Number of encoders: {len(label_encoders)}")
                print(f"   - Available encoders: {list(label_encoders.keys())}")

        if delay_model_data is not None:
            print(f"[OK] Delay prediction model loaded from {models.get('delay_model_path')}")

    except ModelLoadError as e:
        print(f"\n{e}")
        print("[WARNING] Starting with MOCK predictions instead.")
        print("   To enable real predictions, run: python scripts/train.py")

    print("=" * 80)
    print("[OK] FastAPI server ready!")
    print("=" * 80)

@app.on_event("shutdown")
async def shutdown_db_client():
    """Close MongoDB connection on shutdown"""
    await Database.close_db()
    print("[OK] FastAPI server stopped!")

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

async def get_flights_collection():
    """Get flights collection"""
    return Database.get_collection(FLIGHTS_COLLECTION)

async def get_predictions_collection():
    """Get predictions collection"""
    return Database.get_collection(PREDICTIONS_COLLECTION)

def transform_simple_input_with_encoders(request: SimplePredictionRequest) -> pd.DataFrame:
    """
    Transform SimplePredictionRequest to match the EXACT features the model was trained with.
    Loads feature_names.pkl to ensure column names are 100% identical to training.
    """
    global ml_model

    from datetime import datetime as dt

    # Load feature names — CRITICAL for matching training data exactly
    feature_names_path = Path(__file__).parent / "feature_names.pkl"
    expected_features = []
    if feature_names_path.exists():
        try:
            expected_features = joblib.load(feature_names_path)
        except Exception:
            pass

    if not expected_features:
        raise RuntimeError(
            "feature_names.pkl not found! "
            "Run: cd scripts && python train.py"
        )

    # Parse date
    try:
        journey_date = dt.strptime(request.date, "%Y-%m-%d")
        day = journey_date.day
        month = journey_date.month
        year = journey_date.year
    except Exception:
        now = dt.now()
        day = now.day
        month = now.month
        year = now.year

    # Map time period strings to hours
    time_to_hour = {
        'Morning': 8, 'Afternoon': 14, 'Evening': 18,
        'Night': 22, 'Early_Morning': 6, 'Late_Night': 23
    }
    departure_hour = time_to_hour.get(request.departure_time, 8)
    arrival_hour = time_to_hour.get(request.arrival_time, 14)

    # Time period mapping for one-hot columns
    time_period_map = {
        'Morning': 'Morning', 'Afternoon': 'Afternoon',
        'Evening': 'Evening', 'Night': 'Night',
        'Early_Morning': 'Morning', 'Late_Night': 'Night',
    }
    dep_period = time_period_map.get(request.departure_time, 'Morning')
    arr_period = time_period_map.get(request.arrival_time, 'Morning')

    # Build data dict — start with all zeros
    data = {fname: 0 for fname in expected_features}

    # Numeric features (only those that exist in feature_names)
    if 'days_left' in data:
        data['days_left'] = request.days_left
    if 'day' in data:
        data['day'] = day
    if 'month' in data:
        data['month'] = month
    if 'year' in data:
        data['year'] = year
    if 'duration_minutes' in data:
        data['duration_minutes'] = request.duration_minutes
    if 'departure_hour' in data:
        data['departure_hour'] = departure_hour
    if 'arrival_hour' in data:
        data['arrival_hour'] = arrival_hour

    # IMPORTANT: 'stops' is NOT in feature_names (was removed during training).
    # We skip it entirely.

    # Airline one-hot — MATCH EXACT names from feature_names
    # feature_names uses: airline_Air India, airline_AirAsia, airline_IndiGo, etc.
    airline = request.airline.strip()
    airline_feature_map = {
        'AirAsia': 'airline_AirAsia',
        'Air India': 'airline_Air India',
        'Air_India': 'airline_Air India',
        'GO_FIRST': 'airline_GO_FIRST',
        'Go First': 'airline_GO_FIRST',
        'IndiGo': 'airline_IndiGo',
        'Indigo': 'airline_IndiGo',
        'SpiceJet': 'airline_SpiceJet',
        'Vistara': 'airline_Vistara',
    }
    airline_key = airline_feature_map.get(airline)
    if airline_key and airline_key in data:
        data[airline_key] = 1

    # City one-hot — MUST use airport codes, NOT city names!
    # feature_names uses: source_city_BLR, source_city_DEL, etc.
    source = request.source.strip().upper()
    dest = request.destination.strip().upper()
    source_key = f'source_city_{source}'
    dest_key = f'destination_city_{dest}'
    if source_key in data:
        data[source_key] = 1
    if dest_key in data:
        data[dest_key] = 1

    # Class one-hot
    flight_class = request.flight_class.strip()
    class_key = f'class_{flight_class}'
    if class_key in data:
        data[class_key] = 1

    # Time period one-hot
    dep_period_key = f'departure_period_{dep_period}'
    arr_period_key = f'arrival_period_{arr_period}'
    if dep_period_key in data:
        data[dep_period_key] = 1
    if arr_period_key in data:
        data[arr_period_key] = 1

    # Create DataFrame with EXACT column order matching training
    df = pd.DataFrame([data])
    df = df[expected_features]

    return df

def prepare_prediction_dataframe(request: PredictionRequest) -> pd.DataFrame:
    """
    Convert PredictionRequest to pandas DataFrame with ONE-HOT ENCODED features.
    Must match the exact training data structure from cleaned_flights.csv:
    
    Features (30 columns):
    - Numeric: days_left, day, month, year, duration_minutes, stops_numeric, departure_hour, arrival_hour
    - One-hot: airline_*, source_city_*, destination_city_*, class_*, *_period_Unknown
    """
    
    # Initialize all features with 0 (for one-hot encoding)
    data = {
        # Numeric features
        'days_left': request.days_left,
        'day': request.day,
        'month': request.month,
        'year': request.year,
        'duration_minutes': request.duration_minutes,
        'stops_numeric': request.stops,
        'departure_hour': request.departure_hour,
        'arrival_hour': request.arrival_hour,
        
        # One-hot encoded: Airlines
        'airline_AirAsia': 0,
        'airline_Air_India': 0,
        'airline_GO_FIRST': 0,
        'airline_Indigo': 0,
        'airline_SpiceJet': 0,
        'airline_Vistara': 0,
        
        # One-hot encoded: Source cities
        'source_city_Bangalore': 0,
        'source_city_Chennai': 0,
        'source_city_Delhi': 0,
        'source_city_Hyderabad': 0,
        'source_city_Kolkata': 0,
        'source_city_Mumbai': 0,
        
        # One-hot encoded: Destination cities
        'destination_city_Bangalore': 0,
        'destination_city_Chennai': 0,
        'destination_city_Delhi': 0,
        'destination_city_Hyderabad': 0,
        'destination_city_Kolkata': 0,
        'destination_city_Mumbai': 0,
        
        # One-hot encoded: Class
        'class_Business': 0,
        'class_Economy': 0,
        
        # One-hot encoded: Time periods (Unknown flags)
        'departure_period_Unknown': 0,
        'arrival_period_Unknown': 0
    }
    
    # Set the appropriate one-hot encoded values
    
    # Airline mapping
    airline_map = {
        'AirAsia': 'airline_AirAsia',
        'Air India': 'airline_Air_India',
        'Air_India': 'airline_Air_India',
        'GO_FIRST': 'airline_GO_FIRST',
        'IndiGo': 'airline_Indigo',
        'Indigo': 'airline_Indigo',
        'SpiceJet': 'airline_SpiceJet',
        'Vistara': 'airline_Vistara'
    }
    airline_col = airline_map.get(request.airline, f'airline_{request.airline}')
    if airline_col in data:
        data[airline_col] = 1
    
    # Source city mapping
    city_names = {
        'BLR': 'Bangalore',
        'MAA': 'Chennai',
        'DEL': 'Delhi',
        'HYD': 'Hyderabad',
        'CCU': 'Kolkata',
        'BOM': 'Mumbai'
    }
    source_city_name = city_names.get(request.source, request.source)
    source_col = f'source_city_{source_city_name}'
    if source_col in data:
        data[source_col] = 1
    
    # Destination city mapping
    dest_city_name = city_names.get(request.destination, request.destination)
    dest_col = f'destination_city_{dest_city_name}'
    if dest_col in data:
        data[dest_col] = 1
    
    # Flight class
    if request.flight_class == 'Business':
        data['class_Business'] = 1
    else:  # Economy
        data['class_Economy'] = 1
    
    # Time periods - set to 0 (not Unknown)
    # In the training data, departure_period_Unknown and arrival_period_Unknown 
    # are flags for unknown time periods. Since we have valid hours, set to 0.
    data['departure_period_Unknown'] = 0
    data['arrival_period_Unknown'] = 0
    
    # Create DataFrame with single row
    df = pd.DataFrame([data])
    
    return df

def ml_model_prediction(request: PredictionRequest) -> PredictionResult:
    """
    Use the trained ML model to predict flight price.
    Falls back to mock prediction if model is not available.
    """
    global ml_model
    
    if ml_model is None:
        # Fallback to mock prediction
        print("[WARNING] Using mock prediction (model not loaded)")
        legacy_input = PredictionInput(
            airline=request.airline,
            source_city=request.source,
            destination_city=request.destination,
            departure_time=request.departure_time,
            arrival_time=request.arrival_time,
            duration_minutes=request.duration_minutes,
            stops=request.stops,
            flight_class=request.flight_class,
            days_left=request.days_left,
            day=request.day,
            month=request.month,
            departure_hour=request.departure_hour
        )
        return mock_ml_prediction(legacy_input)
    
    try:
        # Prepare input DataFrame
        input_df = prepare_prediction_dataframe(request)
        
        # Make prediction
        predicted_price = ml_model.predict(input_df)[0]
        predicted_price = float(round(predicted_price, 2))
        
        # Calculate confidence score (you can enhance this based on model metrics)
        confidence = 85.0  # Default confidence
        
        # Determine delay risk based on stops
        if request.stops > 1:
            delay_risk = "High"
        elif request.stops == 1:
            delay_risk = "Medium"
        else:
            delay_risk = "Low"
        
        # Calculate price range (±15%)
        price_range = {
            "min": round(predicted_price * 0.85, 2),
            "max": round(predicted_price * 1.15, 2)
        }
        
        return PredictionResult(
            predicted_price=predicted_price,
            confidence_score=confidence,
            delay_risk=delay_risk,
            price_range=price_range,
            features_used={
                "airline": request.airline,
                "route": f"{request.source}-{request.destination}",
                "duration_minutes": request.duration_minutes,
                "class": request.flight_class,
                "days_left": request.days_left
            }
        )
    except Exception as e:
        print(f"[ERROR] ML prediction failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"ML prediction failed: {str(e)}")

def mock_ml_prediction(input_data: PredictionInput) -> PredictionResult:
    """
    Mock ML prediction function.
    TODO: Replace this with actual ML model inference.
    """
    # Base price calculation based on duration
    base_price = 2000 + (input_data.duration_minutes * 15)
    
    # Airline multiplier
    airline_multipliers = {
        "Vistara": 2.5,
        "Air_India": 2.0,
        "Air India": 2.0,
        "IndiGo": 1.0,
        "Indigo": 1.0,
        "SpiceJet": 0.9,
        "GO_FIRST": 0.85,
        "AirAsia": 0.8
    }
    airline_mult = airline_multipliers.get(input_data.airline, 1.0)
    
    # Class multiplier
    class_mult = 3.5 if input_data.flight_class == "Business" else 1.0
    
    # Days left adjustment (early booking discount)
    days_mult = 1.0 - (input_data.days_left / 365) * 0.2
    
    # Calculate predicted price
    predicted_price = base_price * airline_mult * class_mult * days_mult
    predicted_price = round(predicted_price, 2)
    
    # Calculate confidence score (higher for common routes)
    confidence = random.uniform(75, 95)
    
    # Determine delay risk (simple logic)
    if input_data.stops > 1:
        delay_risk = "High"
    elif input_data.stops == 1:
        delay_risk = "Medium"
    else:
        delay_risk = "Low"
    
    # Price range (±20%)
    price_range = {
        "min": round(predicted_price * 0.8, 2),
        "max": round(predicted_price * 1.2, 2)
    }
    
    return PredictionResult(
        predicted_price=predicted_price,
        confidence_score=round(confidence, 2),
        delay_risk=delay_risk,
        price_range=price_range,
        features_used={
            "airline": input_data.airline,
            "route": f"{input_data.source_city}-{input_data.destination_city}",
            "duration_minutes": input_data.duration_minutes,
            "class": input_data.flight_class
        }
    )

# ============================================================================
# ROUTES
# ============================================================================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint"""
    return {
        "message": "[API] Flight Price Prediction API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }

@app.get("/health", response_model=HealthCheck, tags=["Root"])
async def health_check():
    """Health check endpoint - includes database and ML models status"""
    global ml_model, delay_model_data
    
    try:
        # Test database connection
        db = Database.get_database()
        await db.command("ping")
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"
    
    return HealthCheck(
        status="healthy" if db_status == "connected" else "unhealthy",
        database=db_status,
        model_loaded=(ml_model is not None),
        model_path=str(MODEL_PATH),
        delay_model_loaded=(delay_model_data is not None),
        delay_model_path=str(DELAY_MODEL_PATH)
    )

# ============================================================================
# FLIGHT ENDPOINTS
# ============================================================================

@app.post("/flights", response_model=dict, status_code=status.HTTP_201_CREATED, tags=["Flights"])
async def add_flight(flight: FlightCreate, collection=Depends(get_flights_collection)):
    """
    Add a new flight to the database.
    
    - **airline**: Airline name (e.g., IndiGo, Air India)
    - **flight_number**: Flight number (e.g., 6E-2045)
    - **source_city**: Origin city code (e.g., DEL)
    - **destination_city**: Destination city code (e.g., BOM)
    - **price**: Ticket price in INR
    """
    try:
        flight_dict = flight.model_dump()
        flight_dict["created_at"] = datetime.utcnow()
        flight_dict["updated_at"] = datetime.utcnow()
        
        result = await collection.insert_one(flight_dict)
        
        return {
            "message": "Flight added successfully",
            "flight_id": str(result.inserted_id),
            "flight": flight_dict
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error adding flight: {str(e)}")

@app.get("/flights", response_model=List[dict], tags=["Flights"])
async def get_all_flights(
    limit: int = 100,
    skip: int = 0,
    airline: Optional[str] = None,
    source_city: Optional[str] = None,
    destination_city: Optional[str] = None,
    collection=Depends(get_flights_collection)
):
    """
    Get all flights with optional filtering.
    
    - **limit**: Maximum number of flights to return (default: 100)
    - **skip**: Number of flights to skip (pagination)
    - **airline**: Filter by airline
    - **source_city**: Filter by origin city
    - **destination_city**: Filter by destination city
    """
    try:
        # Build query filter
        query = {}
        if airline:
            query["airline"] = airline
        if source_city:
            query["source_city"] = source_city
        if destination_city:
            query["destination_city"] = destination_city
        
        # Query database
        cursor = collection.find(query).skip(skip).limit(limit).sort("created_at", -1)
        flights = await cursor.to_list(length=limit)
        
        # Convert ObjectId to string
        for flight in flights:
            flight["_id"] = str(flight["_id"])
        
        return flights
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching flights: {str(e)}")

@app.get("/flights/{flight_id}", response_model=dict, tags=["Flights"])
async def get_flight_by_id(flight_id: str, collection=Depends(get_flights_collection)):
    """Get a specific flight by ID"""
    try:
        from bson import ObjectId
        flight = await collection.find_one({"_id": ObjectId(flight_id)})
        
        if not flight:
            raise HTTPException(status_code=404, detail="Flight not found")
        
        flight["_id"] = str(flight["_id"])
        return flight
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching flight: {str(e)}")

@app.delete("/flights/{flight_id}", tags=["Flights"])
async def delete_flight(flight_id: str, collection=Depends(get_flights_collection)):
    """Delete a flight by ID"""
    try:
        from bson import ObjectId
        result = await collection.delete_one({"_id": ObjectId(flight_id)})
        
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Flight not found")
        
        return {"message": "Flight deleted successfully", "flight_id": flight_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting flight: {str(e)}")

@app.get("/flights/statistics", response_model=FlightStatistics, tags=["Flights"])
async def get_flight_statistics(collection=Depends(get_flights_collection)):
    """Get statistics about flights in the database"""
    try:
        total_flights = await collection.count_documents({})
        
        # Get unique airlines
        airlines = await collection.distinct("airline")
        
        # Get popular routes
        pipeline = [
            {"$group": {
                "_id": {"source": "$source_city", "destination": "$destination_city"},
                "count": {"$sum": 1},
                "avg_price": {"$avg": "$price"}
            }},
            {"$sort": {"count": -1}},
            {"$limit": 10}
        ]
        routes_cursor = collection.aggregate(pipeline)
        routes = await routes_cursor.to_list(length=10)
        
        # Calculate average price
        price_pipeline = [
            {"$group": {
                "_id": None,
                "avg_price": {"$avg": "$price"},
                "min_price": {"$min": "$price"},
                "max_price": {"$max": "$price"},
                "avg_duration": {"$avg": "$duration_minutes"}
            }}
        ]
        stats_cursor = collection.aggregate(price_pipeline)
        stats = await stats_cursor.to_list(length=1)
        
        if stats:
            stat = stats[0]
            return FlightStatistics(
                total_flights=total_flights,
                airlines=airlines,
                routes=routes,
                avg_price=round(stat["avg_price"], 2),
                price_range={"min": stat["min_price"], "max": stat["max_price"]},
                avg_duration=round(stat["avg_duration"], 2)
            )
        else:
            return FlightStatistics(
                total_flights=0,
                airlines=[],
                routes=[],
                avg_price=0,
                price_range={"min": 0, "max": 0},
                avg_duration=0
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching statistics: {str(e)}")

# ============================================================================
# PREDICTION ENDPOINTS
# ============================================================================

# OLD ENDPOINT - COMMENTED OUT (causes conflict with unified /predict endpoint)
# @app.post("/predict", response_model=PredictionResponse, tags=["Predictions"])
# async def predict_price(
#     input_data: PredictionInput,
#     collection=Depends(get_predictions_collection)
# ):
#     """
#     Predict flight price based on input features.
#     
#     This endpoint will call the ML model to predict flight prices.
#     Currently using a mock prediction function.
#     """
#     try:
#         # Get prediction from ML model (currently mock)
#         prediction = mock_ml_prediction(input_data)
#         
#         # Save prediction to database
#         prediction_doc = PredictionInDB(
#             input_data=input_data.model_dump(),
#             predicted_price=prediction.predicted_price,
#             confidence_score=prediction.confidence_score,
#             delay_risk=prediction.delay_risk
#         )
#         
#         result = await collection.insert_one(prediction_doc.model_dump(by_alias=True))
#         
#         return PredictionResponse(
#             prediction=prediction,
#             saved_id=str(result.inserted_id),
#             timestamp=datetime.utcnow()
#         )
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Prediction error: {str(e)}")

@app.post("/api/v2/predict", response_model=PredictionResponse, tags=["Predictions"])
async def predict_price_v2(
    request: PredictionRequest,
    collection=Depends(get_predictions_collection)
):
    """
    Predict Indian flight price using comprehensive features.
    
    This endpoint uses the full feature set including:
    - Journey date features (day, month, year)
    - Time of day features (departure_hour, arrival_hour)
    - Flight details (airline, source, destination, duration, stops, class)
    - Booking timing (days_left)
    
    Example request:
    ```json
    {
        "airline": "IndiGo",
        "source": "DEL",
        "destination": "BOM",
        "departure_time": "06:30:00",
        "arrival_time": "08:45:00",
        "duration_minutes": 135,
        "day": 25,
        "month": 3,
        "year": 2024,
        "departure_hour": 6,
        "arrival_hour": 8,
        "stops": 0,
        "flight_class": "Economy",
        "days_left": 14
    }
    ```
    """
    try:
        # Use real ML model for prediction
        prediction = ml_model_prediction(request)
        
        # Save prediction to database with full feature set
        prediction_doc = PredictionInDB(
            input_data=request.model_dump(),
            predicted_price=prediction.predicted_price,
            confidence_score=prediction.confidence_score,
            delay_risk=prediction.delay_risk
        )
        
        result = await collection.insert_one(prediction_doc.model_dump(by_alias=True))
        
        return PredictionResponse(
            prediction=prediction,
            saved_id=str(result.inserted_id),
            timestamp=datetime.utcnow()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prediction error: {str(e)}")


@app.get("/predictions", response_model=List[dict], tags=["Predictions"])
async def get_predictions_history(
    limit: int = 50,
    skip: int = 0,
    collection=Depends(get_predictions_collection)
):
    """Get prediction history"""
    try:
        cursor = collection.find().skip(skip).limit(limit).sort("created_at", -1)
        predictions = await cursor.to_list(length=limit)
        
        for pred in predictions:
            pred["_id"] = str(pred["_id"])
        
        return predictions
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching predictions: {str(e)}")

# ============================================================================
# DELAY PREDICTION ENDPOINTS
# ============================================================================

@app.post("/predict-delay", response_model=DelayPredictionResult, tags=["Delay Prediction"])
async def predict_delay(request: DelayPredictionRequest):
    """
    Predict the probability of flight delay.
    
    Returns delay probability (0-100%), prediction status (On-time/Delayed),
    and risk level (Low/Medium/High).
    
    Example request:
    ```json
    {
        "airline": "IndiGo",
        "source_city": "Delhi",
        "destination_city": "Mumbai",
        "departure_time": "Evening",
        "arrival_time": "Night",
        "stops_numeric": 1,
        "duration_minutes": 150,
        "days_left": 7,
        "flight_class": "Economy"
    }
    ```
    """
    global delay_model_data
    
    if delay_model_data is None:
        raise HTTPException(
            status_code=503,
            detail="Delay prediction model not loaded. Please train the model first."
        )
    
    try:
        model = delay_model_data['model']
        feature_columns = delay_model_data['feature_columns']
        
        # Prepare input features
        flight_features = {
            'stops_numeric': request.stops_numeric,
            'days_left': request.days_left,
            'duration_minutes': request.duration_minutes,
            'airline': request.airline,
            'source_city': request.source_city,
            'destination_city': request.destination_city,
            'departure_time': request.departure_time,
            'arrival_time': request.arrival_time,
            'class': request.flight_class
        }
        
        # Create DataFrame and encode
        input_df = pd.DataFrame([flight_features])
        input_encoded = pd.get_dummies(input_df, columns=[
            'airline', 'source_city', 'destination_city',
            'departure_time', 'arrival_time', 'class'
        ], drop_first=True)
        
        # Ensure all training features are present
        for col in feature_columns:
            if col not in input_encoded.columns:
                input_encoded[col] = 0
        
        # Select only the features used in training (in correct order)
        input_encoded = input_encoded[feature_columns]
        
        # Predict probability (probability of class 1 = Delayed)
        delay_probability = model.predict_proba(input_encoded)[0][1]
        
        # Predict class
        prediction = model.predict(input_encoded)[0]
        
        # Determine risk level
        if delay_probability > 0.7:
            risk_level = "High"
        elif delay_probability > 0.4:
            risk_level = "Medium"
        else:
            risk_level = "Low"
        
        return DelayPredictionResult(
            delay_probability=round(delay_probability * 100, 2),
            prediction='Delayed' if prediction == 1 else 'On-time',
            risk_level=risk_level,
            factors={
                'stops': request.stops_numeric,
                'departure_time': request.departure_time,
                'airline': request.airline,
                'days_left': request.days_left,
                'duration': request.duration_minutes
            }
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Delay prediction error: {str(e)}"
        )

# ============================================================================
# UNIFIED PREDICTION ENDPOINT (with Label Encoders)
# ============================================================================

@app.post("/predict", response_model=SimplePredictionResponse, tags=["Unified Prediction"])
async def unified_predict(
    request: SimplePredictionRequest,
    collection=Depends(get_predictions_collection)
):
    """
    🚀 Complete FastAPI endpoint that:
    - Connects to MongoDB using motor
    - Loads flight_model.pkl and label_encoders.pkl
    - Takes JSON input (airline, source, destination, date)
    - Transforms input using encoders
    - Predicts price & delay probability
    - Saves prediction result to MongoDB (for tracking)
    - Returns result as JSON
    
    Example request:
    ```json
    {
        "airline": "IndiGo",
        "source": "Delhi",
        "destination": "Mumbai",
        "date": "2024-06-15",
        "departure_time": "Morning",
        "arrival_time": "Afternoon",
        "stops": 0,
        "flight_class": "Economy",
        "duration_minutes": 135,
        "days_left": 30
    }
    ```
    """
    global ml_model, delay_model_data, label_encoders
    
    # Validate models are loaded
    if ml_model is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Price prediction model not loaded. "
                "Run: python api/model_loader.py  (to check model status) "
                "or: python scripts/train.py  (to train new model)"
            )
        )
    
    if label_encoders is None:
        raise HTTPException(
            status_code=503,
            detail="Label encoders not loaded. Please ensure label_encoders.pkl exists."
        )
    
    try:
        # ========================================
        # STEP 1: Transform input using encoders
        # ========================================
        input_df = transform_simple_input_with_encoders(request)
        
        # ========================================
        # STEP 2: Predict PRICE using flight_model
        # ========================================
        predicted_price = ml_model.predict(input_df)[0]
        predicted_price = float(round(predicted_price, 2))
        
        # Calculate confidence score
        confidence = 87.5  # You can enhance this based on model's actual confidence metrics
        
        # Calculate price range (±12%)
        price_range = {
            "min": round(predicted_price * 0.88, 2),
            "max": round(predicted_price * 1.12, 2)
        }
        
        # ========================================
        # STEP 3: Predict DELAY using delay_model
        # ========================================
        delay_probability = 0.0
        delay_status = "On-time"
        delay_risk = "Low"
        
        if delay_model_data is not None:
            try:
                model = delay_model_data['model']
                feature_columns = delay_model_data['feature_columns']
                
                # Prepare delay prediction features
                delay_features = {
                    'stops_numeric': request.stops,
                    'days_left': request.days_left,
                    'duration_minutes': request.duration_minutes,
                    'airline': request.airline,
                    'source_city': request.source,
                    'destination_city': request.destination,
                    'departure_time': request.departure_time,
                    'arrival_time': request.arrival_time,
                    'class': request.flight_class
                }
                
                # Create DataFrame and one-hot encode
                delay_df = pd.DataFrame([delay_features])
                delay_encoded = pd.get_dummies(delay_df, columns=[
                    'airline', 'source_city', 'destination_city',
                    'departure_time', 'arrival_time', 'class'
                ], drop_first=True)
                
                # Ensure all training features are present
                for col in feature_columns:
                    if col not in delay_encoded.columns:
                        delay_encoded[col] = 0
                
                # Select only the features used in training (in correct order)
                delay_encoded = delay_encoded[feature_columns]
                
                # Predict delay probability
                delay_prob = model.predict_proba(delay_encoded)[0][1]
                delay_probability = round(delay_prob * 100, 2)
                
                # Predict delay class
                delay_pred = model.predict(delay_encoded)[0]
                delay_status = 'Delayed' if delay_pred == 1 else 'On-time'
                
                # Determine risk level
                if delay_probability > 70:
                    delay_risk = "High"
                elif delay_probability > 40:
                    delay_risk = "Medium"
                else:
                    delay_risk = "Low"
            
            except Exception as delay_error:
                print(f"[WARNING] Delay prediction failed: {delay_error}")
                # Continue with default delay values
        
        # ========================================
        # STEP 4: Save to MongoDB
        # ========================================
        try:
            prediction_doc = {
                "input_data": request.model_dump(),
                "predicted_price": predicted_price,
                "confidence_score": confidence,
                "price_range": price_range,
                "delay_probability": delay_probability,
                "delay_status": delay_status,
                "delay_risk": delay_risk,
                "created_at": datetime.utcnow(),
                "model_version": "1.0",
                "encoder_version": "1.0"
            }
            
            print(f"[INFO] Attempting to save prediction to MongoDB...")
            print(f"   Collection: {collection.name if hasattr(collection, 'name') else 'predictions'}")
            print(f"   Document keys: {list(prediction_doc.keys())}")
            
            result = await collection.insert_one(prediction_doc)
            saved_id = str(result.inserted_id)
            
            print(f"[OK] Successfully saved to MongoDB with ID: {saved_id}")
            
        except Exception as save_error:
            print(f"[WARNING] MongoDB save failed: {str(save_error)}")
            import traceback
            traceback.print_exc()
            # Continue without failing the prediction
            saved_id = "not_saved"
        
        # ========================================
        # STEP 5: Return unified response
        # ========================================
        return SimplePredictionResponse(
            predicted_price=predicted_price,
            confidence_score=confidence,
            price_range=price_range,
            delay_probability=delay_probability,
            delay_status=delay_status,
            delay_risk=delay_risk,
            saved_id=saved_id,
            timestamp=datetime.utcnow(),
            input_data=request.model_dump()
        )
    
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        # Log and raise detailed error
        print(f"[ERROR] Prediction error: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Unified prediction error: {str(e)}"
        )

# ============================================================================
# RISK ZONE & ZONE ALERT ENDPOINTS
# ============================================================================

async def get_risk_zones_collection():
    """Get risk_zones collection"""
    return Database.get_collection(RISK_ZONES_COLLECTION)

async def get_zone_alerts_collection():
    """Get zone_alerts collection"""
    return Database.get_collection(ZONE_ALERTS_COLLECTION)

def _severity_to_score(severity: str) -> float:
    """Convert severity string to numeric score"""
    mapping = {"LOW": 25.0, "MEDIUM": 50.0, "HIGH": 75.0, "CRITICAL": 100.0}
    return mapping.get(severity.upper(), 0.0)

def _get_recommendation(severity: str, risk_type: str) -> str:
    """Get recommendation based on severity and risk type"""
    if severity == "CRITICAL":
        return "CANCEL"
    elif severity == "HIGH":
        return "REDIRECT" if risk_type in ["CONFLICT", "SECURITY", "TERROR_ALERT"] else "DELAY"
    elif severity == "MEDIUM":
        return "DELAY"
    return "MONITOR"

def _translate_severity(severity: str) -> str:
    """Translate severity to Vietnamese"""
    mapping = {
        "LOW": "Thấp",
        "MEDIUM": "Trung Bình",
        "HIGH": "Cao",
        "CRITICAL": "Nghiêm Trọng"
    }
    return mapping.get(severity.upper(), severity)

def _translate_risk_type(risk_type: str) -> str:
    """Translate risk type to Vietnamese"""
    mapping = {
        "CONFLICT": "Xung Đột",
        "WEATHER": "Thời Tiết",
        "SECURITY": "An Ninh",
        "VOLCANIC": "Núi Lửa",
        "NATURAL_DISASTER": "Thiên Tai",
        "TERROR_ALERT": "Khủng Bố"
    }
    return mapping.get(risk_type.upper(), risk_type)

def _create_vietnamese_alert_message(severity: str, risk_type: str, zone_name: str, impact_percent: float) -> str:
    """Create Vietnamese alert message"""
    sev_vi = _translate_severity(severity)
    risk_vi = _translate_risk_type(risk_type)
    return f"[CẢNH BÁO] {sev_vi} {risk_vi}: Tuyến bay qua '{zone_name}' có {impact_percent}% xác suất ảnh hưởng."

def _check_flight_zone_overlap(flight_source: str, flight_dest: str, zone: dict) -> bool:
    """Check if flight route overlaps with a risk zone"""
    affected_airports = zone.get("affected_airports", [])
    if not affected_airports:
        return False
    src_upper = flight_source.upper().strip()
    dst_upper = flight_dest.upper().strip()
    affected_upper = [a.upper() for a in affected_airports]
    return src_upper in affected_upper or dst_upper in affected_upper

def _zone_to_dict(zone_doc: dict) -> dict:
    """Convert MongoDB zone document to response dict"""
    doc = dict(zone_doc)
    if "_id" in doc:
        doc["_id"] = str(doc["_id"])
    for key in ["published_at", "updated_at", "created_at", "expected_clearance"]:
        if key in doc and hasattr(doc[key], "isoformat"):
            doc[key] = doc[key].isoformat()
    return doc

def _alert_to_dict(alert_doc: dict) -> dict:
    """Convert MongoDB alert document to response dict"""
    doc = dict(alert_doc)
    if "_id" in doc:
        doc["_id"] = str(doc["_id"])
    if "created_at" in doc and hasattr(doc["created_at"], "isoformat"):
        doc["created_at"] = doc["created_at"].isoformat()
    return doc


# --- RISK ZONES CRUD ---

@app.post("/api/risk-zones", response_model=dict, status_code=status.HTTP_201_CREATED, tags=["Risk Zones"])
async def create_risk_zone(zone: RiskZoneCreate, collection=Depends(get_risk_zones_collection)):
    """Create a new risk zone"""
    try:
        existing = await collection.find_one({"zone_id": zone.zone_id})
        if existing:
            raise HTTPException(status_code=409, detail=f"Zone with id '{zone.zone_id}' already exists")

        zone_dict = zone.model_dump()
        zone_dict["published_at"] = datetime.utcnow()
        zone_dict["updated_at"] = datetime.utcnow()

        result = await collection.insert_one(zone_dict)
        zone_dict["_id"] = str(result.inserted_id)

        for key in ["published_at", "updated_at", "expected_clearance"]:
            if key in zone_dict and hasattr(zone_dict[key], "isoformat"):
                zone_dict[key] = zone_dict[key].isoformat()

        return {"message": "Risk zone created successfully", "zone": zone_dict}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating risk zone: {str(e)}")


@app.get("/api/risk-zones", response_model=ZoneListResponse, tags=["Risk Zones"])
async def get_all_risk_zones(
    status: Optional[str] = None,
    risk_type: Optional[str] = None,
    severity: Optional[str] = None,
    region: Optional[str] = None,
    sort_by: Optional[str] = "updated_at",
    order: Optional[str] = "desc",
    page: int = 1,
    limit: int = 20,
    collection=Depends(get_risk_zones_collection),
):
    """Get all risk zones with optional filtering"""
    try:
        query = {}
        if status:
            query["status"] = status.upper()
        if risk_type:
            query["risk_type"] = risk_type.upper().replace(" ", "_")
        if severity:
            query["severity"] = severity.upper()
        if region:
            query["region"] = region

        total = await collection.count_documents(query)

        sort_order = -1 if order == "desc" else 1
        skip = (page - 1) * limit

        cursor = collection.find(query).sort(sort_by, sort_order).skip(skip).limit(limit)
        zones = await cursor.to_list(length=limit)

        zone_list = [_zone_to_dict(z) for z in zones]

        return ZoneListResponse(
            zones=zone_list,
            total=total,
            page=page,
            limit=limit,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching risk zones: {str(e)}")


@app.get("/api/risk-zones/{zone_id}", response_model=dict, tags=["Risk Zones"])
async def get_risk_zone_by_id(zone_id: str, collection=Depends(get_risk_zones_collection)):
    """Get a specific risk zone by zone_id"""
    try:
        zone = await collection.find_one({"zone_id": zone_id})
        if not zone:
            raise HTTPException(status_code=404, detail=f"Risk zone '{zone_id}' not found")
        return _zone_to_dict(zone)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching risk zone: {str(e)}")


@app.put("/api/risk-zones/{zone_id}", response_model=dict, tags=["Risk Zones"])
async def update_risk_zone(
    zone_id: str,
    update: RiskZoneUpdate,
    collection=Depends(get_risk_zones_collection),
):
    """Update an existing risk zone"""
    try:
        existing = await collection.find_one({"zone_id": zone_id})
        if not existing:
            raise HTTPException(status_code=404, detail=f"Risk zone '{zone_id}' not found")

        update_data = {k: v for k, v in update.model_dump().items() if v is not None}
        if not update_data:
            raise HTTPException(status_code=400, detail="No fields to update")

        update_data["updated_at"] = datetime.utcnow()

        await collection.update_one({"zone_id": zone_id}, {"$set": update_data})

        updated = await collection.find_one({"zone_id": zone_id})
        return {"message": "Risk zone updated successfully", "zone": _zone_to_dict(updated)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating risk zone: {str(e)}")


@app.delete("/api/risk-zones/{zone_id}", tags=["Risk Zones"])
async def delete_risk_zone(
    zone_id: str,
    zones_collection=Depends(get_risk_zones_collection),
    alerts_collection=Depends(get_zone_alerts_collection),
):
    """Delete a risk zone and its related alerts"""
    try:
        result = await zones_collection.delete_one({"zone_id": zone_id})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail=f"Risk zone '{zone_id}' not found")

        await alerts_collection.delete_many({"zone_id": zone_id})

        return {"message": f"Risk zone '{zone_id}' and related alerts deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting risk zone: {str(e)}")


# --- ZONE ALERTS ---

@app.get("/api/zone-alerts", response_model=AlertListResponse, tags=["Zone Alerts"])
async def get_all_zone_alerts(
    is_read: Optional[bool] = None,
    severity: Optional[str] = None,
    flight_id: Optional[str] = None,
    zone_id: Optional[str] = None,
    page: int = 1,
    limit: int = 50,
    collection=Depends(get_zone_alerts_collection),
):
    """Get all zone alerts with optional filtering"""
    try:
        query = {"is_dismissed": False}
        if is_read is not None:
            query["is_read"] = is_read
        if severity:
            query["severity"] = severity.upper()
        if flight_id:
            query["flight_id"] = flight_id
        if zone_id:
            query["zone_id"] = zone_id

        unread_count = await collection.count_documents({"is_read": False, "is_dismissed": False})
        total = await collection.count_documents(query)
        skip = (page - 1) * limit

        cursor = collection.find(query).sort("created_at", -1).skip(skip).limit(limit)
        alerts = await cursor.to_list(length=limit)

        alert_list = [_alert_to_dict(a) for a in alerts]

        return AlertListResponse(
            alerts=alert_list,
            total=total,
            unread_count=unread_count,
            page=page,
            limit=limit,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching zone alerts: {str(e)}")


@app.get("/api/zone-alerts/{alert_id}", response_model=dict, tags=["Zone Alerts"])
async def get_zone_alert_by_id(alert_id: str, collection=Depends(get_zone_alerts_collection)):
    """Get a specific zone alert by alert_id"""
    try:
        alert = await collection.find_one({"alert_id": alert_id})
        if not alert:
            raise HTTPException(status_code=404, detail=f"Zone alert '{alert_id}' not found")
        return _alert_to_dict(alert)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching zone alert: {str(e)}")


@app.put("/api/zone-alerts/{alert_id}", response_model=dict, tags=["Zone Alerts"])
async def update_zone_alert(
    alert_id: str,
    update: ZoneAlertUpdate,
    collection=Depends(get_zone_alerts_collection),
):
    """Update a zone alert (mark read, dismiss, etc.)"""
    try:
        existing = await collection.find_one({"alert_id": alert_id})
        if not existing:
            raise HTTPException(status_code=404, detail=f"Zone alert '{alert_id}' not found")

        update_data = {k: v for k, v in update.model_dump().items() if v is not None}
        if not update_data:
            raise HTTPException(status_code=400, detail="No fields to update")

        await collection.update_one({"alert_id": alert_id}, {"$set": update_data})

        updated = await collection.find_one({"alert_id": alert_id})
        return {"message": "Zone alert updated successfully", "alert": _alert_to_dict(updated)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating zone alert: {str(e)}")


@app.put("/api/zone-alerts/bulk-read", response_model=dict, tags=["Zone Alerts"])
async def bulk_mark_alerts_read(
    alert_ids: List[str],
    collection=Depends(get_zone_alerts_collection),
):
    """Mark multiple zone alerts as read"""
    try:
        result = await collection.update_many(
            {"alert_id": {"$in": alert_ids}},
            {"$set": {"is_read": True}}
        )
        return {"message": f"Marked {result.modified_count} alerts as read"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error bulk updating alerts: {str(e)}")


@app.get("/api/zone-alerts/flight/{flight_id}", response_model=List[dict], tags=["Zone Alerts"])
async def get_alerts_for_flight(
    flight_id: str,
    collection=Depends(get_zone_alerts_collection),
):
    """Get all zone alerts for a specific flight"""
    try:
        cursor = collection.find({"flight_id": flight_id, "is_dismissed": False}).sort("created_at", -1)
        alerts = await cursor.to_list(length=100)
        return [_alert_to_dict(a) for a in alerts]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching alerts for flight: {str(e)}")


@app.post("/api/zone-alerts/generate-for-flight/{flight_id}", response_model=dict, tags=["Zone Alerts"])
async def generate_alerts_for_flight(
    flight_id: str,
    zones_collection=Depends(get_risk_zones_collection),
    alerts_collection=Depends(get_zone_alerts_collection),
    flights_collection=Depends(get_flights_collection),
):
    """Generate zone alerts for a specific flight based on active risk zones"""
    try:
        from bson import ObjectId
        flight = await flights_collection.find_one({"_id": ObjectId(flight_id)})
        if not flight:
            raise HTTPException(status_code=404, detail=f"Flight '{flight_id}' not found")

        source_city = flight.get("source_city", "")
        dest_city = flight.get("destination_city", "")
        flight_number = flight.get("flight_number", "UNKNOWN")

        active_zones_cursor = zones_collection.find({"status": {"$in": ["ACTIVE", "MONITORING"]}})
        active_zones = await active_zones_cursor.to_list(length=100)

        new_alerts = []
        for zone in active_zones:
            if _check_flight_zone_overlap(source_city, dest_city, zone):
                alert = ZoneAlertCreate(
                    zone_id=zone["zone_id"],
                    zone_name=zone["name"],
                    flight_id=str(flight_id),
                    flight_number=flight_number,
                    route=f"{source_city} → {dest_city}",
                    risk_type=zone["risk_type"],
                    severity=zone["severity"],
                    message=f"Flight {flight_number} route {source_city}→{dest_city} passes through or near risk zone '{zone['name']}' ({zone['risk_type']})",
                    recommendation=_get_recommendation(zone["severity"], zone["risk_type"]),
                )
                alert_dict = alert.model_dump()
                alert_dict["created_at"] = datetime.utcnow()
                await alerts_collection.insert_one(alert_dict)
                new_alerts.append(alert_dict)

        return {
            "message": f"Generated {len(new_alerts)} alerts for flight {flight_number}",
            "alerts": [_alert_to_dict(a) for a in new_alerts],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating alerts: {str(e)}")


# --- FLIGHT ZONE IMPACT CHECK ---

@app.post("/api/flights/check-zone-impact/{flight_id}", response_model=FlightZoneImpact, tags=["Flight Zone Impact"])
async def check_flight_zone_impact(
    flight_id: str,
    zones_collection=Depends(get_risk_zones_collection),
    alerts_collection=Depends(get_zone_alerts_collection),
    flights_collection=Depends(get_flights_collection),
):
    """Check zone impact for a single flight"""
    try:
        from bson import ObjectId
        flight = await flights_collection.find_one({"_id": ObjectId(flight_id)})
        if not flight:
            raise HTTPException(status_code=404, detail=f"Flight '{flight_id}' not found")

        source_city = flight.get("source_city", "")
        dest_city = flight.get("destination_city", "")
        flight_number = flight.get("flight_number", "UNKNOWN")
        route_str = f"{source_city} → {dest_city}"

        active_zones_cursor = zones_collection.find({"status": {"$in": ["ACTIVE", "MONITORING"]}})
        active_zones = await active_zones_cursor.to_list(length=100)

        affected_zones = []
        recommendations = set()
        alert_ids = []

        for zone in active_zones:
            if _check_flight_zone_overlap(source_city, dest_city, zone):
                affected_zones.append(AffectedZone(
                    zone_id=zone["zone_id"],
                    zone_name=zone["name"],
                    severity=zone["severity"],
                    risk_type=zone["risk_type"],
                    recommendation=_get_recommendation(zone["severity"], zone["risk_type"]),
                ))
                recommendations.add(_get_recommendation(zone["severity"], zone["risk_type"]))

                alert = ZoneAlertCreate(
                    zone_id=zone["zone_id"],
                    zone_name=zone["name"],
                    flight_id=str(flight_id),
                    flight_number=flight_number,
                    route=route_str,
                    risk_type=zone["risk_type"],
                    severity=zone["severity"],
                    message=f"Flight {flight_number} ({route_str}) passes through risk zone '{zone['name']}' ({zone['severity']} {zone['risk_type']})",
                    recommendation=_get_recommendation(zone["severity"], zone["risk_type"]),
                )
                alert_dict = alert.model_dump()
                alert_dict["created_at"] = datetime.utcnow()
                result = await alerts_collection.insert_one(alert_dict)
                alert_ids.append(alert_dict["alert_id"])

        overall_risk = 0.0
        if affected_zones:
            overall_risk = max(_severity_to_score(z.severity) for z in affected_zones)

        return FlightZoneImpact(
            flight_id=str(flight_id),
            flight_number=flight_number,
            route=route_str,
            is_affected=len(affected_zones) > 0,
            affected_zones=affected_zones,
            overall_risk_score=overall_risk,
            recommendations=list(recommendations),
            alert_ids=alert_ids,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error checking zone impact: {str(e)}")


@app.post("/api/flights/check-zone-impact", response_model=BulkZoneImpactResponse, tags=["Flight Zone Impact"])
async def bulk_check_flight_zone_impact(
    request: BulkZoneImpactRequest,
    zones_collection=Depends(get_risk_zones_collection),
    alerts_collection=Depends(get_zone_alerts_collection),
    flights_collection=Depends(get_flights_collection),
):
    """Check zone impact for multiple flights"""
    results = []
    affected_count = 0

    for flight_id in request.flight_ids:
        try:
            from bson import ObjectId
            flight = await flights_collection.find_one({"_id": ObjectId(flight_id)})
            if not flight:
                continue

            source_city = flight.get("source_city", "")
            dest_city = flight.get("destination_city", "")
            flight_number = flight.get("flight_number", "UNKNOWN")
            route_str = f"{source_city} → {dest_city}"

            active_zones_cursor = zones_collection.find({"status": {"$in": ["ACTIVE", "MONITORING"]}})
            active_zones = await active_zones_cursor.to_list(length=100)

            affected_zones = []
            recommendations = set()
            alert_ids = []

            for zone in active_zones:
                if _check_flight_zone_overlap(source_city, dest_city, zone):
                    affected_zones.append(AffectedZone(
                        zone_id=zone["zone_id"],
                        zone_name=zone["name"],
                        severity=zone["severity"],
                        risk_type=zone["risk_type"],
                        recommendation=_get_recommendation(zone["severity"], zone["risk_type"]),
                    ))
                    recommendations.add(_get_recommendation(zone["severity"], zone["risk_type"]))

                    alert = ZoneAlertCreate(
                        zone_id=zone["zone_id"],
                        zone_name=zone["name"],
                        flight_id=str(flight_id),
                        flight_number=flight_number,
                        route=route_str,
                        risk_type=zone["risk_type"],
                        severity=zone["severity"],
                        message=f"Flight {flight_number} ({route_str}) passes through risk zone '{zone['name']}' ({zone['severity']} {zone['risk_type']})",
                        recommendation=_get_recommendation(zone["severity"], zone["risk_type"]),
                    )
                    alert_dict = alert.model_dump()
                    alert_dict["created_at"] = datetime.utcnow()
                    result = await alerts_collection.insert_one(alert_dict)
                    alert_ids.append(alert_dict["alert_id"])

            overall_risk = 0.0
            if affected_zones:
                overall_risk = max(_severity_to_score(z.severity) for z in affected_zones)

            is_affected = len(affected_zones) > 0
            if is_affected:
                affected_count += 1

            results.append(FlightZoneImpact(
                flight_id=str(flight_id),
                flight_number=flight_number,
                route=route_str,
                is_affected=is_affected,
                affected_zones=affected_zones,
                overall_risk_score=overall_risk,
                recommendations=list(recommendations),
                alert_ids=alert_ids,
            ))
        except Exception:
            continue

    return BulkZoneImpactResponse(
        results=results,
        total_flights=len(results),
        affected_flights=affected_count,
        timestamp=datetime.utcnow(),
    )


# --- ZONE STATISTICS ---

@app.get("/api/zones/statistics", response_model=ZoneStatistics, tags=["Zone Statistics"])
async def get_zone_statistics(
    zones_collection=Depends(get_risk_zones_collection),
    alerts_collection=Depends(get_zone_alerts_collection),
    flights_collection=Depends(get_flights_collection),
):
    """Get comprehensive statistics for risk zones and alerts"""
    try:
        total_zones = await zones_collection.count_documents({})
        active_zones = await zones_collection.count_documents({"status": "ACTIVE"})
        monitoring_zones = await zones_collection.count_documents({"status": "MONITORING"})
        cleared_zones = await zones_collection.count_documents({"status": "CLEARED"})
        total_alerts = await alerts_collection.count_documents({"is_dismissed": False})
        unread_alerts = await alerts_collection.count_documents({"is_read": False, "is_dismissed": False})
        total_flights = await flights_collection.count_documents({})

        severity_pipeline = [
            {"$group": {"_id": "$severity", "count": {"$sum": 1}}}
        ]
        severity_cursor = zones_collection.aggregate(severity_pipeline)
        zones_by_severity = {s["_id"]: s["count"] async for s in severity_cursor}

        risk_pipeline = [
            {"$group": {"_id": "$risk_type", "count": {"$sum": 1}}}
        ]
        risk_cursor = zones_collection.aggregate(risk_pipeline)
        zones_by_risk_type = {r["_id"]: r["count"] async for r in risk_cursor}

        region_pipeline = [
            {"$group": {"_id": "$region", "count": {"$sum": 1}}}
        ]
        region_cursor = zones_collection.aggregate(region_pipeline)
        zones_by_region = {r["_id"]: r["count"] async for r in region_cursor}

        alerts_cursor = alerts_collection.find({"is_dismissed": False}).sort("created_at", -1).limit(10)
        recent_alerts = await alerts_cursor.to_list(length=10)
        recent_alerts_list = [_alert_to_dict(a) for a in recent_alerts]

        affected_flights = await alerts_collection.distinct("flight_id", {"is_dismissed": False})

        return ZoneStatistics(
            total_zones=total_zones,
            active_zones=active_zones,
            monitoring_zones=monitoring_zones,
            cleared_zones=cleared_zones,
            total_alerts=total_alerts,
            unread_alerts=unread_alerts,
            zones_by_severity=zones_by_severity,
            zones_by_risk_type=zones_by_risk_type,
            zones_by_region=zones_by_region,
            recent_alerts=recent_alerts_list,
            affected_flights_count=len(affected_flights),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching zone statistics: {str(e)}")


@app.get("/api/zones/active", response_model=List[dict], tags=["Zone Statistics"])
async def get_active_zones(
    collection=Depends(get_risk_zones_collection),
):
    """Get all currently active risk zones (ACTIVE or MONITORING status)"""
    try:
        cursor = collection.find(
            {"status": {"$in": ["ACTIVE", "MONITORING"]}}
        ).sort("severity", -1).sort("updated_at", -1)
        zones = await cursor.to_list(length=100)
        return [_zone_to_dict(z) for z in zones]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching active zones: {str(e)}")


# --- SEED TEST DATA ---

@app.post("/api/zones/seed-test-data", response_model=dict, tags=["Test Data"])
async def seed_test_data(
    zones_collection=Depends(get_risk_zones_collection),
    alerts_collection=Depends(get_zone_alerts_collection),
    flights_collection=Depends(get_flights_collection),
):
    """Seed database with test risk zones, flights, and alerts"""
    try:
        existing_zones = await zones_collection.count_documents({})
        if existing_zones > 0:
            return {"message": "Test data already exists", "zones_count": existing_zones}

        test_zones = [
            {
                "zone_id": "zone_001",
                "name": "Vùng Xung Đột Ukraine",
                "region": "Europe",
                "country_codes": ["UA", "RU"],
                "coordinates": {"lat_min": 44.0, "lat_max": 52.0, "lon_min": 22.0, "lon_max": 40.0},
                "risk_type": "CONFLICT",
                "severity": "CRITICAL",
                "status": "ACTIVE",
                "description": "Xung đột quân sự đang diễn ra trong không phận Ukraine. Tất cả các chuyến bay bị cấm. Nhiều khu vực không phận đang đóng cửa.",
                "affected_airports": ["KBP", "IEV", "ODS", "HRK", "VIN"],
                "flight_route_impact_percent": 95.0,
                "source": "NOTAM / ICAO",
                "color_code": "#DC2626",
                "icon": "alert-triangle",
                "expected_clearance": None,
                "tags": ["war", "military", "airspace-closure", "europe"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
            {
                "zone_id": "zone_002",
                "name": "Căng Thẳng Trung Đông",
                "region": "Middle East",
                "country_codes": ["IR", "IQ", "SY", "IL"],
                "coordinates": {"lat_min": 29.0, "lat_max": 38.0, "lon_min": 38.0, "lon_max": 50.0},
                "risk_type": "CONFLICT",
                "severity": "HIGH",
                "status": "ACTIVE",
                "description": "Căng thẳng khu vực đang diễn ra ảnh hưởng đến không phận Trung Đông. Một số tuyến bay gặp trễ và chuyển hướng.",
                "affected_airports": ["THR", "BGW", "DOH", "CAI", "AMM"],
                "flight_route_impact_percent": 60.0,
                "source": "EASA / News Agencies",
                "color_code": "#F97316",
                "icon": "shield-alert",
                "expected_clearance": datetime(2026, 6, 30),
                "tags": ["tensions", "regional-conflict", "middle-east"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
            {
                "zone_id": "zone_003",
                "name": "Bất Ổn Dân Sự Myanmar",
                "region": "Asia",
                "country_codes": ["MM"],
                "coordinates": {"lat_min": 10.0, "lat_max": 28.0, "lon_min": 92.0, "lon_max": 102.0},
                "risk_type": "CONFLICT",
                "severity": "MEDIUM",
                "status": "ACTIVE",
                "description": "Bất ổn dân sự và lo ngại an ninh ở một số khu vực Myanmar ảnh hưởng đến các chuyến bay nội địa và khu vực.",
                "affected_airports": ["RGN", "MDL", "NPT"],
                "flight_route_impact_percent": 40.0,
                "source": "IATA / Regional Authority",
                "color_code": "#F59E0B",
                "icon": "alert-triangle",
                "expected_clearance": None,
                "tags": ["civil-unrest", "security", "southeast-asia"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
            {
                "zone_id": "zone_004",
                "name": "Hoạt Động Núi Lửa Nhật Bản",
                "region": "Asia",
                "country_codes": ["JP"],
                "coordinates": {"lat_min": 30.0, "lat_max": 46.0, "lon_min": 129.0, "lon_max": 146.0},
                "risk_type": "VOLCANIC",
                "severity": "MEDIUM",
                "status": "MONITORING",
                "description": "Phát hiện hoạt động núi lửa gia tăng. Cảnh báo tro núi lửa đang có hiệu lực tại một số sân bay. Đang giám sát chặt chẽ.",
                "affected_airports": ["NRT", "HND", "FUK", "NGO", "CTS"],
                "flight_route_impact_percent": 25.0,
                "source": "VAAC Tokyo / JMA",
                "color_code": "#8B5CF6",
                "icon": "volcano",
                "expected_clearance": None,
                "tags": ["volcano", "ash-advisory", "east-asia"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
            {
                "zone_id": "zone_005",
                "name": "Hệ Thống Bão Bắc Đại Tây Dương",
                "region": "Americas",
                "country_codes": ["US", "CA"],
                "coordinates": {"lat_min": 35.0, "lat_max": 55.0, "lon_min": -75.0, "lon_max": -50.0},
                "risk_type": "WEATHER",
                "severity": "MEDIUM",
                "status": "ACTIVE",
                "description": "Hệ thống bão mùa đông nghiêm trọng ảnh hưởng đến các tuyến xuyên Đại Tây Dương. Dự kiến có độ rung và có thể trễ 30-60 phút.",
                "affected_airports": ["JFK", "LAX", "ORD", "BOS", "YYZ"],
                "flight_route_impact_percent": 35.0,
                "source": "NOAA / FAA",
                "color_code": "#3B82F6",
                "icon": "cloud-lightning",
                "expected_clearance": datetime(2026, 3, 25),
                "tags": ["storm", "winter-weather", "transatlantic"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
            {
                "zone_id": "zone_006",
                "name": "Phun Trào Núi Lửa Indonesia",
                "region": "Asia",
                "country_codes": ["ID"],
                "coordinates": {"lat_min": -10.0, "lat_max": 8.0, "lon_min": 95.0, "lon_max": 142.0},
                "risk_type": "VOLCANIC",
                "severity": "LOW",
                "status": "MONITORING",
                "description": "Phun trào núi lửa tạo ra đám mây tro. Các Trung tâm Cảnh báo Tro Núi Lửa (VAAC) đang giám sát. Tác động nhỏ đến các chuyến bay.",
                "affected_airports": ["CGK", "SUB", "DPS", "UPG"],
                "flight_route_impact_percent": 15.0,
                "source": "VAAC Darwin",
                "color_code": "#A855F7",
                "icon": "volcano",
                "expected_clearance": None,
                "tags": ["volcano", "ash-cloud", "southeast-asia"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
            {
                "zone_id": "zone_007",
                "name": "Cảnh Báo An Ninh Sahel",
                "region": "Africa",
                "country_codes": ["ML", "NE", "BF", "NI"],
                "coordinates": {"lat_min": 12.0, "lat_max": 23.0, "lon_min": -6.0, "lon_max": 16.0},
                "risk_type": "SECURITY",
                "severity": "HIGH",
                "status": "ACTIVE",
                "description": "Mức độ đe dọa an ninh tăng cao trên toàn khu vực Sahel. Một số hạn chế không phận đang có hiệu lực. Khuyến nghị chuyển hướng.",
                "affected_airports": ["BKO", "NIM", "OUA", "FLO"],
                "flight_route_impact_percent": 50.0,
                "source": "UN / Regional Security",
                "color_code": "#EF4444",
                "icon": "shield-alert",
                "expected_clearance": None,
                "tags": ["security", "terrorism", "africa"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
            {
                "zone_id": "zone_008",
                "name": "Thời Tiết Cao Nguyên Tây Tạng",
                "region": "Asia",
                "country_codes": ["CN"],
                "coordinates": {"lat_min": 26.0, "lat_max": 39.0, "lon_min": 73.0, "lon_max": 105.0},
                "risk_type": "WEATHER",
                "severity": "LOW",
                "status": "ACTIVE",
                "description": "Báo cáo độ rung nghiêm trọng và gió mạnh trên các tuyến bay Cao Nguyên Tây Tạng. Có thể trễ nhẹ. Theo dõi cập nhật.",
                "affected_airports": ["CTU", "LXA", "KTM", "DEL"],
                "flight_route_impact_percent": 10.0,
                "source": "CAAC / Meteorological",
                "color_code": "#06B6D4",
                "icon": "cloud-lightning",
                "expected_clearance": None,
                "tags": ["weather", "turbulence", "central-asia"],
                "published_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            },
        ]

        await zones_collection.insert_many(test_zones)

        airlines = ["IndiGo", "Air India", "SpiceJet", "Vistara", "AirAsia"]
        routes = [
            ("DEL", "BOM"), ("BOM", "DEL"), ("BLR", "DEL"), ("DEL", "CCU"),
            ("MAA", "BOM"), ("HYD", "DEL"), ("BLR", "BOM"), ("DEL", "MAA"),
            ("BOM", "BLR"), ("CCU", "BLR"),
        ]
        test_flights = []
        for i in range(10):
            airline = airlines[i % len(airlines)]
            src, dst = routes[i % len(routes)]
            fn = f"{airline[:2].upper()}-{2001 + i}"
            test_flights.append({
                "airline": airline,
                "flight_number": fn,
                "source_city": src,
                "destination_city": dst,
                "departure_time": f"{6 + i:02d}:30:00",
                "arrival_time": f"{8 + i:02d}:45:00",
                "duration_minutes": 90 + random.randint(30, 120),
                "stops": random.randint(0, 1),
                "flight_class": "Economy",
                "days_left": random.randint(3, 45),
                "price": round(random.uniform(2500, 12000), 2),
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            })

        flight_results = await flights_collection.insert_many(test_flights)
        flight_ids = [str(fid) for fid in flight_results.inserted_ids]

        active_zones = await zones_collection.find(
            {"status": {"$in": ["ACTIVE", "MONITORING"]}}
        ).to_list(length=100)

        generated_alerts = 0
        for zone in active_zones:
            if zone["flight_route_impact_percent"] >= 30:
                for j in range(min(3, len(test_flights))):
                    alert = ZoneAlertCreate(
                        zone_id=zone["zone_id"],
                        zone_name=zone["name"],
                        flight_id=flight_ids[j] if j < len(flight_ids) else None,
                        flight_number=test_flights[j]["flight_number"] if j < len(test_flights) else None,
                        route=f"{test_flights[j]['source_city']} → {test_flights[j]['destination_city']}" if j < len(test_flights) else None,
                        risk_type=zone["risk_type"],
                        severity=zone["severity"],
                        message=_create_vietnamese_alert_message(
                            zone["severity"],
                            zone["risk_type"],
                            zone["name"],
                            zone["flight_route_impact_percent"]
                        ),
                        recommendation=_get_recommendation(zone["severity"], zone["risk_type"]),
                    )
                    alert_dict = alert.model_dump()
                    alert_dict["created_at"] = datetime.utcnow()
                    await alerts_collection.insert_one(alert_dict)
                    generated_alerts += 1

        return {
            "message": "Test data seeded successfully",
            "zones_created": len(test_zones),
            "flights_created": len(test_flights),
            "alerts_generated": generated_alerts,
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error seeding test data: {str(e)}")


# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler"""
    return JSONResponse(
        status_code=500,
        content={
            "message": "Internal server error",
            "detail": str(exc)
        }
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
