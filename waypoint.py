# main_tsp_script.py
import pandas as pd
import requests
import folium
import polyline
import numpy as np
from python_tsp.heuristics import solve_tsp_simulated_annealing
import json

# --- Configuration ---
# Set the base URL for your local OSRM server
OSRM_BASE_URL = "http://127.0.0.1:5000"

# Set the path to your locations data file
DATA_FILE = "data/enriched_locations.csv"

# --- Define your start, end, and intermediate points here ---
# These names must exactly match a 'Location Name' in your locations.csv file.

# The route will start and end at this location.
ARRIVAL_LOCATION_NAME = "Itanagar"

# The destination is just another point to be visited in the optimal tour.
DESTINATION_LOCATION_NAME = "Tawang Monastery"

# List all other locations you want to include in the route.
# You can add as many as you like.
WAYPOINTS_TO_VISIT = [
    "Tawang War Memorial",
    "Bomdila Monastery",
    "Ziro Valley",
    "Bhalukpong",
    "Gorsam Chorten",
]

# --- Helper Functions ---


def load_data(filepath):
    """Loads location data from a CSV file into a pandas DataFrame."""
    try:
        df = pd.read_csv(filepath)
        df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
        df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
        df.dropna(subset=["latitude", "longitude", "Location Name"], inplace=True)
        return df
    except FileNotFoundError:
        print(f"Error: The data file was not found at {filepath}.")
        return None


def get_duration_matrix(coords_list):
    """
    Fetches matrices of travel durations and distances between all pairs of coordinates
    using the OSRM table service for efficiency.
    Returns (duration_matrix, distance_matrix) as numpy arrays.
    """
    # Format coordinates for OSRM API: {lon},{lat};{lon},{lat}...
    coords_str = ";".join([f"{lon},{lat}" for lat, lon in coords_list])
    url = f"{OSRM_BASE_URL}/table/v1/driving/{coords_str}?annotations=duration,distance"

    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        data = response.json()

        with open("osrm_response.json", "w") as f:
            json.dump(data, f, indent=4)
        if data["code"] == "Ok":
            duration_matrix = np.array(data["durations"])
            distance_matrix = np.array(data["distances"])
            return duration_matrix, distance_matrix
        else:
            print(
                f"OSRM could not generate matrices. Response: {data.get('message', 'No message')}"
            )
            return None, None
    except requests.exceptions.RequestException as e:
        print(f"Failed to connect to OSRM server: {e}")
        return None, None


def get_route_geometry(start_coords, end_coords):
    """Fetches the detailed route geometry (a list of points) for a single leg of the journey."""
    lon1, lat1 = start_coords[1], start_coords[0]
    lon2, lat2 = end_coords[1], end_coords[0]

    url = f"{OSRM_BASE_URL}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=full&geometries=polyline"

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
        if data["code"] == "Ok" and data["routes"]:
            route_polyline = data["routes"][0]["geometry"]
            # Decode polyline to a list of (lat, lon) tuples
            return polyline.decode(route_polyline)
        return []
    except requests.exceptions.RequestException:
        return []  # Return empty list on failure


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
    """Main function to run the TSP route optimization."""
    print("--- Starting TSP Route Optimization Script ---")

    df = load_data(DATA_FILE)
    if df is None:
        return

    # 1. Consolidate all locations to visit
    all_location_names = (
        [ARRIVAL_LOCATION_NAME] + [DESTINATION_LOCATION_NAME] + WAYPOINTS_TO_VISIT
    )
    # Ensure no duplicates
    all_location_names = sorted(
        list(set(all_location_names)), key=all_location_names.index
    )

    # 2. Get data for the selected locations
    locations_df = df[df["Location Name"].isin(all_location_names)].set_index(
        "Location Name"
    )
    # Reorder the DataFrame to ensure the arrival location is first (index 0 for TSP)
    locations_df = locations_df.loc[all_location_names]

    if len(locations_df) != len(all_location_names):
        print(
            "Error: One or more specified location names were not found in the CSV file."
        )
        found_names = set(locations_df.index)
        missing_names = set(all_location_names) - found_names
        print(f"Missing: {', '.join(missing_names)}")
        return

    coords_list = list(zip(locations_df["latitude"], locations_df["longitude"]))

    print(f"Calculating travel time matrix for {len(coords_list)} locations...")
    print(coords_list)
    # 3. Get the duration matrix from OSRM
    duration_matrix, distance_matrix = get_duration_matrix(coords_list)
    if duration_matrix is None:
        print("Could not proceed without a duration matrix. Exiting.")
        return

    print(duration_matrix)
    # 4. Solve the TSP
    print("Solving the Traveling Salesperson Problem...")
    permutation, total_duration_seconds = solve_tsp_simulated_annealing(distance_matrix)

    # 5. Reconstruct the ordered route
    ordered_names = locations_df.index[permutation].tolist()
    # The route is a cycle, so we add the start point at the end to show the return trip
    route_display = ordered_names + [ordered_names[0]]
    total_duration_minutes = total_duration_seconds / 60

    print("\n--- Optimal Route Found ---")
    print(f"Total Estimated Travel Time: {total_duration_minutes:.2f} minutes")
    print(" -> ".join(route_display))

    total_days_required = total_duration_minutes / (
        8 * 60
    )  # Assuming 8 hours of travel per day

    # 6. Create and save the map
    print("\nGenerating interactive map...")
    map_center = [locations_df["latitude"].mean(), locations_df["longitude"].mean()]
    m = folium.Map(location=map_center, zoom_start=10, tiles="CartoDB positron")

    # Draw each leg of the optimized route
    for i in range(len(ordered_names)):
        start_name = ordered_names[i]
        # Connect to the next point in the permutation, or back to the start
        end_name = (
            ordered_names[i + 1] if i + 1 < len(ordered_names) else ordered_names[0]
        )

        start_coords = (
            locations_df.loc[start_name, "latitude"],
            locations_df.loc[start_name, "longitude"],
        )
        end_coords = (
            locations_df.loc[end_name, "latitude"],
            locations_df.loc[end_name, "longitude"],
        )

        route_geometry = get_route_geometry(start_coords, end_coords)
        if route_geometry:
            folium.PolyLine(
                locations=route_geometry, color="blue", weight=4, opacity=0.8
            ).add_to(m)

    # Add numbered markers for each location
    for i, name in enumerate(ordered_names):
        location_data = locations_df.loc[name]
        folium.Marker(
            location=[location_data["latitude"], location_data["longitude"]],
            popup=f"<b>{i+1}. {name}</b><br>({location_data['Location Type']})",
            tooltip=f"Stop {i+1}: {name}",
            icon=folium.Icon(color="red", icon="info-sign"),
        ).add_to(m)

    map_filename = "optimal_route_map.html"
    m.save(map_filename)
    print(f"\n>>> Map has been saved successfully as '{map_filename}'")
    print("--- Script Finished ---")


if __name__ == "__main__":
    main()
