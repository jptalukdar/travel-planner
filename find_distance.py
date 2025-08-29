# -*- coding: utf-8 -*-
"""
This script calculates the driving distance and duration between two plus codes
by querying a local OSRM server.

Required libraries:
- requests: To make HTTP requests to the OSRM API.
- openlocationcode-python: To decode plus codes into latitude/longitude.

Install them using pip:
pip install requests openlocationcode-python
"""

import requests
from openlocationcode import openlocationcode  # type: ignore
import polyline  # type: ignore
import traceback

# --- Configuration ---
# Set the base URL for your local OSRM server.
# The default is http://localhost:5000.
OSRM_BASE_URL = "http://localhost:5000"


def decode_plus_code(plus_code: str) -> tuple[float, float] | None:
    """
    Decodes a plus code into a (latitude, longitude) tuple.

    Args:
        plus_code: The plus code string to decode.

    Returns:
        A tuple containing (latitude, longitude) or None if invalid.
    """
    if not openlocationcode.isValid(plus_code):
        print(f"Error: Invalid plus code provided: '{plus_code}'")
        return None

    # Recover the full plus code if it's a shortened version
    # Using a reference location in Guwahati, Assam for accuracy
    guwahati_lat, guwahati_lon = 26.1445, 91.7362
    full_plus_code = openlocationcode.recoverNearest(
        plus_code, guwahati_lat, guwahati_lon
    )

    decoded_area = openlocationcode.decode(full_plus_code)

    # Return the center of the decoded area
    return decoded_area.latitudeCenter, decoded_area.longitudeCenter


def get_route_from_osrm(
    start_coords: tuple[float, float], end_coords: tuple[float, float]
) -> dict | None:
    """
    Fetches route information from the OSRM server.

    Args:
        start_coords: A (latitude, longitude) tuple for the start point.
        end_coords: A (latitude, longitude) tuple for the end point.

    Returns:
        A dictionary with the parsed JSON response or None on error.
    """
    # OSRM API expects coordinates in {longitude},{latitude} format
    start_lon, start_lat = start_coords[1], start_coords[0]
    end_lon, end_lat = end_coords[1], end_coords[0]

    # Construct the request URL
    request_url = (
        f"{OSRM_BASE_URL}/route/v1/driving/"
        f"{start_lon},{start_lat};{end_lon},{end_lat}"
    )

    print(f"Querying OSRM server: {request_url}")

    try:
        response = requests.get(request_url)
        response.raise_for_status()  # Raise an exception for bad status codes (4xx or 5xx)

        data = response.json()

        # Check if OSRM found a route
        if data.get("code") != "Ok":
            print(f"Error from OSRM: {data.get('message', 'No route found.')}")
            return None

        return data

    except requests.exceptions.RequestException as e:
        print(f"Error connecting to OSRM server: {e}")
        print("Please ensure the OSRM Docker container is running and accessible.")
        return None
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return None


def find_location_at_time(
    start_coords: tuple[float, float],
    end_coords: tuple[float, float],
    target_duration_seconds: int,
) -> tuple[float, float] | None:
    """
    Finds the geographic coordinate along a route after a specific travel time.

    Args:
        start_coords: A (latitude, longitude) tuple for the start point.
        end_coords: A (latitude, longitude) tuple for the end point.
        target_duration_seconds: The elapsed time in seconds.

    Returns:
        A (latitude, longitude) tuple of the location, or None if an error occurs.
    """
    start_lon, start_lat = start_coords[1], start_coords[0]
    end_lon, end_lat = end_coords[1], end_coords[0]

    # Construct the request URL with annotations enabled
    request_url = (
        f"{OSRM_BASE_URL}/route/v1/driving/"
        f"{start_lon},{start_lat};{end_lon},{end_lat}?annotations=true"
    )

    print(f"\nQuerying OSRM for annotated route: {request_url}")

    try:
        response = requests.get(request_url)
        response.raise_for_status()
        data = response.json()

        if data.get("code") != "Ok":
            print(f"Error from OSRM: {data.get('message', 'No route found.')}")
            return None

        route = data["routes"][0]
        total_duration = route["duration"]

        if target_duration_seconds > total_duration:
            print(
                f"Error: Target time ({target_duration_seconds}s) is greater than the total trip duration ({total_duration:.0f}s)."
            )
            return None

        if target_duration_seconds < 0:
            print("Error: Target time must be a positive number.")
            return None

        # Decode the route geometry into a list of (lat, lon) coordinates
        # Note: The polyline library decodes to (lat, lon) order.
        coordinates = polyline.decode(route["geometry"])
        durations = route["legs"][0]["annotation"]["duration"]
        print(len(durations), durations)
        print(len(coordinates), coordinates)
        # --- FIX: Add a check to prevent IndexError ---
        # The number of coordinates should be one more than the number of durations.
        # This check handles edge cases where OSRM data might be inconsistent.
        if len(coordinates) <= len(durations):
            print(
                "Warning: OSRM data mismatch. Cannot reliably calculate intermediate location."
            )
            print(
                f"  Coordinates found: {len(coordinates)}, Durations found: {len(durations)}"
            )
            # As a fallback, return the final destination if the target time is the total duration
            if target_duration_seconds == total_duration and coordinates:
                return coordinates[-1]
            return None

        cumulative_duration = 0.0

        for i, segment_duration in enumerate(durations):
            if cumulative_duration + segment_duration >= target_duration_seconds:
                # This is the segment where our target time falls.
                time_into_segment = target_duration_seconds - cumulative_duration
                fraction_along_segment = (
                    time_into_segment / segment_duration if segment_duration > 0 else 0
                )

                start_node = coordinates[i]
                end_node = coordinates[i + 1]

                # Linear interpolation to find the precise point
                interp_lat = (
                    start_node[0]
                    + (end_node[0] - start_node[0]) * fraction_along_segment
                )
                interp_lon = (
                    start_node[1]
                    + (end_node[1] - start_node[1]) * fraction_along_segment
                )

                return (interp_lat, interp_lon)

            cumulative_duration += segment_duration

        # Fallback in case of floating point inaccuracies, return the last coordinate
        return coordinates[-1] if coordinates else None

    except requests.exceptions.RequestException as e:
        print(f"Error connecting to OSRM server: {e}")
        return None
    except (KeyError, IndexError) as e:
        print(f"Error parsing OSRM response. Missing expected data: {e}")
        print(traceback.format_exc())
        return None


def main():
    """
    Main function to run the distance calculation.
    """
    print("--- OSRM Plus Code Distance Calculator ---")

    # Example Plus Codes for locations in Guwahati, Assam
    # Guwahati Railway Station and Lokpriya Gopinath Bordoloi International Airport (GAU)
    plus_code1 = "7MVHHVP5+M3X"
    plus_code2 = "7MVJ7CC9+6C4"

    print(f"\nCalculating route between:")
    print(f"  Start: {plus_code1}")
    print(f"  End:   {plus_code2}")
    print("-" * 30)

    # 1. Decode plus codes to coordinates
    start_coords = decode_plus_code(plus_code1)
    end_coords = decode_plus_code(plus_code2)
    print(f"  Start: {start_coords}")
    print(f"  End:   {end_coords}")
    if not start_coords or not end_coords:
        print("Could not proceed due to invalid plus codes.")
        return

    # 2. Get the route from OSRM
    route_data = get_route_from_osrm(start_coords, end_coords)

    if not route_data:
        print("Failed to get route information.")
        return

    # 3. Extract and display the results
    try:
        # The first route in the list is typically the fastest
        route_info = route_data["routes"][0]
        distance_meters = route_info["distance"]
        duration_seconds = route_info["duration"]

        # Convert to more readable units
        distance_km = distance_meters / 1000
        duration_minutes = duration_seconds / 60
        average_speed_kmh = distance_km / (duration_seconds / 3600)
        print("\n--- Route Found! ---")
        print(f"Distance: {distance_km:.2f} km")
        print(f"Duration: {duration_minutes:.2f} minutes")
        print(f"Average Speed: {average_speed_kmh:.2f} km/h")
        print("--------------------")

        location = find_location_at_time(
            start_coords, end_coords, target_duration_seconds=1800
        )
        if location:
            print(f"\nLocation after 10 minutes (600 seconds): {location}")
        else:
            print("Could not determine location after 10 minutes.")

    except (KeyError, IndexError):
        print("Error: Could not parse distance and duration from OSRM response.")
        print("Received data:", route_data)


if __name__ == "__main__":
    main()
