# main.py
# -*- coding: utf-8 -*-

"""
This script enriches a list of location data from a CSV file with geographic
information (latitude, longitude, and plus code) using the free Nominatim
geocoding service. It then writes the enriched data to a new CSV file.

Prerequisites:
You need to install the 'geopy' and 'openlocationcode-python' libraries.
You can install them using pip:
pip install geopy openlocationcode-python
"""

import time
import os
import csv
import json
import pandas as pd
from geopy.geocoders import Nominatim, Geokeo  # type: ignore
from openlocationcode.openlocationcode import encode  # type: ignore


def get_geo_details(
    location_name: str, geolocator: Nominatim, fallback_geolocator: Geokeo
) -> dict | None:
    """
    Fetches geographic details (latitude, longitude) for a given location name.

    Args:
        location_name (str): The name of the location to geocode (e.g., "Eiffel Tower, Paris").
        geolocator (Nominatim): An instance of the Nominatim geolocator.

    Returns:
        dict: A dictionary containing 'latitude' and 'longitude', or None if not found.
    """
    try:
        # Geocode the location name
        location = geolocator.geocode(location_name)

        if location:
            return {"latitude": location.latitude, "longitude": location.longitude}
        else:
            # Fallback to Geokeo if Nominatim fails
            location = fallback_geolocator.geocode(location_name)
            if location:
                return {"latitude": location.latitude, "longitude": location.longitude}
            else:
                print(
                    f"Warning: Location '{location_name}' not found in both geocoders."
                )
            return None
    except Exception as e:
        print(f"An error occurred while geocoding '{location_name}': {e}")
        return None


def generate_plus_code(latitude: float, longitude: float) -> str:
    """
    Generates a Plus Code (Open Location Code) from latitude and longitude.

    Args:
        latitude (float): The latitude of the location.
        longitude (float): The longitude of the location.

    Returns:
        str: The generated Plus Code.
    """
    return encode(latitude, longitude)


def enrich_location_data(locations: list) -> list:
    """
    Enriches a list of location dictionaries with geo-details.

    This function iterates through a list of locations, fetches their
    latitude and longitude, generates a plus code, and adds these
    features to each location's dictionary.

    Args:
        locations (list): A list of dictionaries, where each dictionary
                          represents a location.

    Returns:
        list: The list of locations with added geo-features.
    """
    # Initialize the Nominatim geolocator.
    # It's good practice to set a custom user_agent for your application.
    geolocator = Nominatim(user_agent="location_enricher_app_v2")
    fallback_geolocator = Geokeo("0ace12beb727181c76de9e6fd79a0630")

    enriched_locations = []

    for location in locations:
        location_name = location
        if not location_name:
            print(f"Skipping entry due to missing 'location_name': {location}")
            enriched_locations.append(location)  # Append as is or skip
            continue

        print(f"Processing: {location_name}...")

        # Get latitude and longitude
        geo_details = get_geo_details(location_name, geolocator, fallback_geolocator)

        # Create a copy to avoid modifying the original dict in the loop
        updated_location = {
            "location_name": location_name,
        }

        if geo_details:
            lat = geo_details["latitude"]
            lon = geo_details["longitude"]

            # Add the new features
            updated_location["latitude"] = lat
            updated_location["longitude"] = lon
            updated_location["plus_code"] = generate_plus_code(lat, lon)
        else:
            # Set default values if location not found
            updated_location["latitude"] = None
            updated_location["longitude"] = None
            updated_location["plus_code"] = None

        enriched_locations.append(updated_location)

        # IMPORTANT: Be respectful of the free API's usage policy.
        # Add a delay between requests to avoid getting blocked.
        time.sleep(1)  # 1-second delay is recommended for Nominatim
        print(f"Enriched data: {updated_location}\n")

    return enriched_locations


def process_locations_from_csv(input_path: str, output_path: str):
    """
    Reads locations from a CSV, enriches them, and writes to a new CSV.

    Args:
        input_path (str): The path to the input CSV file.
        output_path (str): The path where the output CSV file will be saved.
    """
    # 1. Read data from the input CSV
    print(f"Reading locations from {input_path}...")
    # locations_to_process = []

    df = pd.read_csv(input_path)

    locations_to_process = df["Location Name"].tolist()

    # 2. Enrich the location data
    print("\nStarting location data enrichment process...")
    enriched_data = enrich_location_data(locations_to_process)
    print("\nEnrichment process completed.")

    # 3. Write the enriched data to the output CSV
    if not enriched_data:
        print("No data to write to output file.")
        return

    print(f"Writing enriched data to {output_path}...")
    # Get all possible headers from the enriched data
    # Convert enriched_data to a DataFrame for easier merging
    enriched_df = pd.DataFrame(enriched_data)

    # Merge enriched columns back to the original dataframe using location_name
    df = df.merge(
        enriched_df[["location_name", "latitude", "longitude", "plus_code"]],
        left_on="Location Name",
        right_on="location_name",
        how="left",
    )

    # Remove the duplicate location_name column from enriched_df
    df = df.drop(columns=["location_name"])

    # Drop all rows where latitude is null
    df = df.dropna(subset=["latitude"])

    df.to_csv(output_path, index=False)
    print("Data successfully written.")


def create_sample_csv(file_path: str):
    """Creates a sample input CSV file if one doesn't exist."""
    if os.path.exists(file_path):
        return

    print(f"Creating sample input file at: {file_path}")
    sample_data = [
        {
            "location_name": "Taj Mahal, Agra",
            "location_type": "attraction",
            "cost": 50,
            "additional_metadata": json.dumps({"visiting_hours": "Sunrise to Sunset"}),
        },
        {
            "location_name": "The Oberoi Amarvilas, Agra",
            "location_type": "stay",
            "cost": 500,
            "additional_metadata": json.dumps({"rating": 5}),
        },
        {
            "location_name": "Pinch of Spice, Agra",
            "location_type": "food",
            "cost": 40,
            "additional_metadata": json.dumps({"cuisine": "North Indian"}),
        },
        {
            "location_name": "A Fake Place That Does Not Exist",
            "location_type": "attraction",
            "cost": 0,
            "additional_metadata": json.dumps({}),
        },
    ]
    headers = ["location_name", "location_type", "cost", "additional_metadata"]
    with open(file_path, mode="w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=headers)
        writer.writeheader()
        writer.writerows(sample_data)


if __name__ == "__main__":
    # Define the directory and file paths
    data_directory = "data"
    input_csv_path = os.path.join(data_directory, "input_locations.csv")
    output_csv_path = os.path.join(data_directory, "enriched_locations.csv")

    # Create the data directory if it doesn't exist
    os.makedirs(data_directory, exist_ok=True)

    # Run the main processing function
    process_locations_from_csv(input_csv_path, output_csv_path)
