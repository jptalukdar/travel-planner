# main_app.py
import streamlit as st
import pandas as pd
import requests
import folium
from streamlit_folium import st_folium
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderUnavailable
from shapely.geometry import Point, LineString
import polyline
import time

# --- Configuration ---
# Set the base URL for your local OSRM server
OSRM_BASE_URL = "http://127.0.0.1:5000"

# Set the path to your locations data file
# Make sure this CSV file is in the same directory as your Streamlit script
DATA_FILE = "data/enriched_locations.csv"

# Define the search radius around the route in kilometers.
# The app will find all locations from your dataset within this distance of the route.
ROUTE_BUFFER_KM = 2.0

# --- Helper Functions ---


@st.cache_data
def load_data(filepath):
    """
    Loads location data from a CSV file into a pandas DataFrame.
    Uses Streamlit's caching to avoid reloading data on every app rerun.
    """
    try:
        df = pd.read_csv(filepath)
        # Ensure latitude and longitude columns are numeric
        df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
        df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
        df.dropna(subset=["latitude", "longitude", "Location Name"], inplace=True)
        return df
    except FileNotFoundError:
        st.error(f"Error: The data file was not found at {filepath}.")
        st.error(
            "Please make sure 'locations.csv' is in the same folder as the Streamlit app."
        )
        return None


def get_osrm_route(start_coords, end_coords):
    """
    Fetches the driving route between two points from the OSRM server.
    The route geometry is returned as a decoded list of (longitude, latitude) tuples.
    """
    # OSRM API expects coordinates in {longitude},{latitude} format
    lon1, lat1 = start_coords[1], start_coords[0]
    lon2, lat2 = end_coords[1], end_coords[0]

    url = f"{OSRM_BASE_URL}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=full&geometries=polyline"

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()  # Raise an exception for bad status codes (4xx or 5xx)
        data = response.json()

        if data["code"] == "Ok" and data["routes"]:
            # Decode the polyline geometry to get a list of [lat, lon] coordinates
            route_polyline = data["routes"][0]["geometry"]
            decoded_points = polyline.decode(route_polyline)
            # OSRM returns (lat, lon), but Shapely expects (lon, lat)
            return [(lon, lat) for lat, lon in decoded_points]
        else:
            st.error(
                f"OSRM could not find a route. OSRM response: {data.get('message', 'No message')}"
            )
            return None
    except requests.exceptions.RequestException as e:
        st.error(f"Failed to connect to OSRM server at {OSRM_BASE_URL}.")
        st.error("Please ensure the OSRM server is running and accessible.")
        return None


def km_to_degrees(km, latitude):
    """
    Approximates a distance in kilometers to a distance in degrees.
    This is used to create the buffer around the route line.
    """
    # 1 degree of latitude is approximately 111.1 km everywhere.
    return km / 111.1


# --- Streamlit App UI and Logic ---

st.set_page_config(layout="wide")
st.title("📍 Route-Based Location Finder")
st.markdown("Select a start and end point to find interesting places along the route.")

# Load the location data
df = load_data(DATA_FILE)

if df is not None:
    location_names = df["Location Name"].unique().tolist()

    # User inputs for arrival and destination using dropdowns
    col1, col2 = st.columns(2)
    with col1:
        arrival_location_name = st.selectbox(
            "Choose Arrival Location:",
            options=location_names,
            index=0,  # Default to the first location
        )
    with col2:
        destination_location_name = st.selectbox(
            "Choose Destination Location:",
            options=location_names,
            index=(
                len(location_names) - 1 if len(location_names) > 1 else 0
            ),  # Default to the last location
        )

    if st.button("Find Places on Route", type="primary"):
        if arrival_location_name and destination_location_name:
            if arrival_location_name == destination_location_name:
                st.warning(
                    "Arrival and Destination locations cannot be the same. Please choose different locations."
                )
            else:
                with st.spinner("Calculating route and finding places..."):
                    # 1. Get coordinates for selected locations directly from the DataFrame
                    start_location_data = df[
                        df["Location Name"] == arrival_location_name
                    ].iloc[0]
                    end_location_data = df[
                        df["Location Name"] == destination_location_name
                    ].iloc[0]

                    start_coords = (
                        start_location_data["latitude"],
                        start_location_data["longitude"],
                    )
                    end_coords = (
                        end_location_data["latitude"],
                        end_location_data["longitude"],
                    )

                    # 2. Get the route from OSRM
                    route_points = get_osrm_route(start_coords, end_coords)

                    if route_points:
                        # 3. Filter locations that are on or near the route
                        route_line = LineString(route_points)
                        # Create a buffer polygon around the route line
                        buffer_in_degrees = km_to_degrees(
                            ROUTE_BUFFER_KM, start_coords[0]
                        )
                        route_buffer = route_line.buffer(buffer_in_degrees)

                        # Check which points from the DataFrame fall within the buffer
                        df["on_route"] = df.apply(
                            lambda row: Point(row["longitude"], row["latitude"]).within(
                                route_buffer
                            ),
                            axis=1,
                        )
                        filtered_df = df[df["on_route"]].copy().reset_index(drop=True)

                        # 4. Display the results
                        st.subheader(
                            f"Found {len(filtered_df)} locations within {ROUTE_BUFFER_KM} km of the route"
                        )
                        if not filtered_df.empty:
                            st.dataframe(
                                filtered_df[
                                    [
                                        "Location Name",
                                        "Location Type",
                                        "Best Time to Visit",
                                        "Description",
                                    ]
                                ]
                            )
                        else:
                            st.info(
                                "No locations from your dataset were found along this route. Try increasing the search radius or using a different route."
                            )

                        # 5. Create and display the map
                        map_center = [
                            (start_coords[0] + end_coords[0]) / 2,
                            (start_coords[1] + end_coords[1]) / 2,
                        ]
                        m = folium.Map(
                            location=map_center, zoom_start=10, tiles="CartoDB positron"
                        )

                        # Add the calculated route to the map
                        folium.PolyLine(
                            locations=[(lat, lon) for lon, lat in route_points],
                            color="blue",
                            weight=5,
                            opacity=0.7,
                            tooltip="Calculated Route",
                        ).add_to(m)

                        # Add markers for start and end points
                        folium.Marker(
                            location=start_coords,
                            popup=f"<b>Start:</b> {arrival_location_name}",
                            icon=folium.Icon(color="green", icon="play"),
                        ).add_to(m)
                        folium.Marker(
                            location=end_coords,
                            popup=f"<b>End:</b> {destination_location_name}",
                            icon=folium.Icon(color="red", icon="stop"),
                        ).add_to(m)

                        # Add markers for each filtered location
                        for _, row in filtered_df.iterrows():
                            folium.Marker(
                                location=[row["latitude"], row["longitude"]],
                                popup=f"<b>{row['Location Name']}</b> ({row['Location Type']})<br><br>{row['Description']}",
                                tooltip=row["Location Name"],
                                icon=folium.Icon(color="purple", icon="info-sign"),
                            ).add_to(m)

                        # Render the map in Streamlit
                        st_folium(m, width="100%", height=600)

            time.sleep(10)
        else:
            st.warning("Please select both an arrival and a destination location.")
