# main_script.py
import pandas as pd
import requests
import folium
from shapely.geometry import Point, LineString
import polyline

# --- Configuration ---
# Set the base URL for your local OSRM server
OSRM_BASE_URL = "http://127.0.0.1:5000"

# Set the path to your locations data file
DATA_FILE = "data/enriched_locations.csv"

# Define the search radius around the route in kilometers.
ROUTE_BUFFER_KM = 5.0  # Increased slightly for better results in a script

# --- Define your start and end points here ---
# These names must exactly match a 'Location Name' in your locations.csv file.
ARRIVAL_LOCATION_NAME = "Bomdila Monastery"
DESTINATION_LOCATION_NAME = "Tawang Monastery"


# --- Helper Functions ---


def load_data(filepath):
    """
    Loads location data from a CSV file into a pandas DataFrame.
    """
    try:
        df = pd.read_csv(filepath)
        df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
        df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
        df.dropna(subset=["latitude", "longitude", "Location Name"], inplace=True)
        return df
    except FileNotFoundError:
        print(f"Error: The data file was not found at {filepath}.")
        print("Please make sure 'locations.csv' is in the same folder as this script.")
        return None


def get_osrm_route(start_coords, end_coords):
    """
    Fetches the driving route between two points from the OSRM server.
    """
    lon1, lat1 = start_coords[1], start_coords[0]
    lon2, lat2 = end_coords[1], end_coords[0]

    url = f"{OSRM_BASE_URL}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=full&geometries=polyline"

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()

        if data["code"] == "Ok" and data["routes"]:
            route_polyline = data["routes"][0]["geometry"]
            decoded_points = polyline.decode(route_polyline)
            return [(lon, lat) for lat, lon in decoded_points]
        else:
            print(
                f"OSRM could not find a route. Response: {data.get('message', 'No message')}"
            )
            return None
    except requests.exceptions.RequestException:
        print(f"Failed to connect to OSRM server at {OSRM_BASE_URL}.")
        print("Please ensure the OSRM server is running and accessible.")
        return None


def km_to_degrees(km, latitude):
    """
    Approximates a distance in kilometers to a distance in degrees.
    """
    return km / 111.1


# --- Main Execution Logic ---


def main():
    """
    Main function to run the location finding process.
    """
    print("--- Starting Route-Based Location Finder Script ---")

    # Load the location data
    df = load_data(DATA_FILE)
    if df is None:
        return  # Exit if data loading failed

    # 1. Get coordinates for selected locations
    try:
        start_location_data = df[df["Location Name"] == ARRIVAL_LOCATION_NAME].iloc[0]
        end_location_data = df[df["Location Name"] == DESTINATION_LOCATION_NAME].iloc[0]
    except IndexError:
        print("Error: Arrival or Destination name not found in the CSV file.")
        print(
            f"Please ensure '{ARRIVAL_LOCATION_NAME}' and '{DESTINATION_LOCATION_NAME}' are in 'locations.csv'."
        )
        return

    start_coords = (start_location_data["latitude"], start_location_data["longitude"])
    end_coords = (end_location_data["latitude"], end_location_data["longitude"])

    print(
        f"Calculating route from '{ARRIVAL_LOCATION_NAME}' to '{DESTINATION_LOCATION_NAME}'..."
    )

    # 2. Get the route from OSRM
    route_points = get_osrm_route(start_coords, end_coords)

    if route_points:
        # 3. Filter locations near the route
        route_line = LineString(route_points)
        buffer_in_degrees = km_to_degrees(ROUTE_BUFFER_KM, start_coords[0])
        route_buffer = route_line.buffer(buffer_in_degrees)

        df["on_route"] = df.apply(
            lambda row: Point(row["longitude"], row["latitude"]).within(route_buffer),
            axis=1,
        )
        filtered_df = df[df["on_route"]].copy().reset_index(drop=True)

        # 4. Display the results in the console
        print(
            f"\n>>> Found {len(filtered_df)} locations within {ROUTE_BUFFER_KM} km of the route:"
        )
        if not filtered_df.empty:
            print(
                filtered_df[
                    ["Location Name", "Location Type", "Best Time to Visit"]
                ].to_string()
            )
        else:
            print("No locations from your dataset were found along this route.")

        # 5. Create and save the map
        map_center = [
            (start_coords[0] + end_coords[0]) / 2,
            (start_coords[1] + end_coords[1]) / 2,
        ]
        m = folium.Map(location=map_center, zoom_start=10, tiles="CartoDB positron")

        folium.PolyLine(
            locations=[(lat, lon) for lon, lat in route_points],
            color="blue",
            weight=5,
            opacity=0.7,
            tooltip="Calculated Route",
        ).add_to(m)

        folium.Marker(
            location=start_coords,
            popup=f"<b>Start:</b> {ARRIVAL_LOCATION_NAME}",
            icon=folium.Icon(color="green", icon="play"),
        ).add_to(m)
        folium.Marker(
            location=end_coords,
            popup=f"<b>End:</b> {DESTINATION_LOCATION_NAME}",
            icon=folium.Icon(color="red", icon="stop"),
        ).add_to(m)

        for _, row in filtered_df.iterrows():
            folium.Marker(
                location=[row["latitude"], row["longitude"]],
                popup=f"<b>{row['Location Name']}</b> ({row['Location Type']})<br><br>{row['Description']}",
                tooltip=row["Location Name"],
                icon=folium.Icon(color="purple", icon="info-sign"),
            ).add_to(m)

        # Save map to an HTML file
        map_filename = "route_map.html"
        m.save(map_filename)
        print(f"\n>>> Map has been saved successfully as '{map_filename}'")
        print("--- Script Finished ---")


if __name__ == "__main__":
    main()
