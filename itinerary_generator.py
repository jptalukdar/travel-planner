# itinerary_generator.py
import pandas as pd
import requests
import numpy as np
from python_tsp.heuristics import solve_tsp_simulated_annealing
from math import radians, sin, cos, sqrt, atan2
import json
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)

# --- Configuration ---

# Set the base URL for your local OSRM server
OSRM_BASE_URL = "http://127.0.0.1:5000"

# --- Main Classes ---


class DataManager:
    """Handles loading and managing data from CSV files."""

    def __init__(self, locations_filepath, stays_filepath=None):
        """
        Initializes the DataManager with file paths.

        Args:
            locations_filepath (str): Path to the main locations CSV.
            stays_filepath (str, optional): Path to the stay/hotel locations CSV.
        """
        self.locations_filepath = locations_filepath
        self.stays_filepath = stays_filepath

    def load_locations(self):
        """
        Loads location data from the CSV file into a pandas DataFrame.
        Expected columns: 'Location Name', 'latitude', 'longitude'.
        """
        try:
            df = pd.read_csv(self.locations_filepath)
            df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
            df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
            df.dropna(subset=["latitude", "longitude", "Location Name"], inplace=True)
            print("✅ Locations data loaded successfully.")
            return df
        except FileNotFoundError:
            print(
                f"❌ Error: The locations file was not found at {self.locations_filepath}."
            )
            return None

    def load_stays(self):
        """
        Loads stay/hotel data from the CSV file.
        Expected columns: 'name', 'latitude', 'longitude', 'avg_price'.
        """
        if not self.stays_filepath:
            print("⚠️ Warning: Stays filepath not provided. Cannot load stay data.")
            return None
        try:
            df = pd.read_csv(self.stays_filepath)
            df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
            df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
            df["avg_price"] = pd.to_numeric(df["avg_price"], errors="coerce")
            df.dropna(
                subset=["latitude", "longitude", "name", "avg_price"], inplace=True
            )
            print("✅ Stays data loaded successfully.")
            return df
        except FileNotFoundError:
            print(f"❌ Error: The stays file was not found at {self.stays_filepath}.")
            return None


class OSRMHandler:
    """Handles all API interactions with the OSRM server."""

    def __init__(self, base_url):
        """
        Initializes the OSRMHandler with the server's base URL.
        """
        self.base_url = base_url

    def get_matrices(self, coords_list):
        """
        Fetches matrices of travel durations and distances from OSRM.

        Args:
            coords_list (list): A list of (latitude, longitude) tuples.

        Returns:
            tuple: A tuple containing (duration_matrix, distance_matrix) as numpy arrays.
                   Returns (None, None) on failure.
        """
        coords_str = ";".join([f"{lon},{lat}" for lat, lon in coords_list])
        url = f"{self.base_url}/table/v1/driving/{coords_str}?annotations=duration,distance"

        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data["code"] == "Ok":
                return np.array(data["durations"]), np.array(data["distances"])
            else:
                print(f"❌ OSRM Error: {data.get('message', 'No message')}")
                return None, None
        except requests.exceptions.RequestException as e:
            print(
                f"❌ Failed to connect to OSRM server at {self.base_url}. Is it running?"
            )
            print(f"   Error details: {e}")
            return None, None


class ItineraryPlanner:
    """Orchestrates the creation of a travel itinerary."""

    def __init__(self, anchor_names, locations_df, stays_df, osrm_handler):
        """
        Initializes the planner.

        Args:
            anchor_names (list): A list of 'Location Name' strings to visit.
            locations_df (pd.DataFrame): DataFrame with all possible locations.
            stays_df (pd.DataFrame): DataFrame with all possible stays.
            osrm_handler (OSRMHandler): An instance of the OSRMHandler.
        """
        self.anchor_names = sorted(list(set(anchor_names)), key=anchor_names.index)
        self.locations_df = locations_df
        self.stays_df = stays_df
        self.osrm_handler = osrm_handler
        self.route_info = {}

    def _haversine_distance(self, lat1, lon1, lat2, lon2):
        """Calculates distance between two points in kilometers."""
        R = 6371.0  # Earth radius in kilometers
        lat1_rad, lon1_rad = radians(lat1), radians(lon1)
        lat2_rad, lon2_rad = radians(lat2), radians(lon2)

        dlon = lon2_rad - lon1_rad
        dlat = lat2_rad - lat1_rad

        a = sin(dlat / 2) ** 2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon / 2) ** 2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        return R * c

    def _solve_tsp(self):
        """
        Prepares data and solves the Traveling Salesperson Problem.
        Returns the optimized route information.
        """
        # Filter the main dataframe to only include our anchor points
        plan_df = self.locations_df[
            self.locations_df["Location Name"].isin(self.anchor_names)
        ].set_index("Location Name")
        plan_df = plan_df.loc[
            self.anchor_names
        ]  # Ensure original order is respected (start point is first)

        if len(plan_df) != len(self.anchor_names):
            found = set(plan_df.index)
            missing = set(self.anchor_names) - found
            print(f"❌ Error: Missing location data for: {', '.join(missing)}")
            return None

        coords_list = list(zip(plan_df["latitude"], plan_df["longitude"]))
        duration_matrix, distance_matrix = self.osrm_handler.get_matrices(coords_list)

        if duration_matrix is None:
            return None

        # Solve TSP based on distance to find the shortest path
        permutation, total_distance_meters = solve_tsp_simulated_annealing(
            distance_matrix
        )

        # Reconstruct the ordered route and calculate total duration
        ordered_df = plan_df.iloc[permutation]
        total_duration_seconds = 0
        for i in range(len(permutation) - 1):
            start_node = permutation[i]
            end_node = permutation[i + 1]
            total_duration_seconds += duration_matrix[start_node][end_node]
        # Add return trip to start
        total_duration_seconds += duration_matrix[permutation[-1]][permutation[0]]

        return {
            "ordered_df": ordered_df,
            "permutation": permutation,
            "duration_matrix": duration_matrix,
            "total_distance_km": total_distance_meters / 1000,
            "total_travel_time_hr": total_duration_seconds / 3600,
        }

    def _find_nearby_stays(self, stay_point_coords, radius_km=10):
        """Finds stays within a given radius of a coordinate."""
        if self.stays_df is None:
            return pd.DataFrame()  # Return empty dataframe if no stay data

        lat, lon = stay_point_coords
        distances = self.stays_df.apply(
            lambda row: self._haversine_distance(
                lat, lon, row["latitude"], row["longitude"]
            ),
            axis=1,
        )
        return (
            self.stays_df[distances <= radius_km]
            .sort_values("avg_price")
            .to_dict("records")
        )

    def create_itinerary(
        self, max_activity_hours=9.0, activity_multiplier=2.5, stay_search_radius_km=10
    ):
        """
        Generates the full itinerary details.

        Args:
            max_activity_hours (float): Max hours per day for driving and visiting.
            activity_multiplier (float): Factor to estimate total activity time from travel time.
                                         (e.g., 2.5 means 1hr driving = 2.5hrs total activity)
            stay_search_radius_km (float): Radius to search for hotels around a stay point.

        Returns:
            dict: A dictionary containing the complete itinerary plan.
        """
        print("\n🔄 Starting Itinerary Creation...")

        # 1. Get TSP Path
        self.route_info = self._solve_tsp()
        if not self.route_info:
            print("❌ Itinerary creation failed during TSP solving.")
            return None

        print("✅ TSP route calculated successfully.")

        # 2. Calculate number of days
        total_activity_time_hr = (
            self.route_info["total_travel_time_hr"] * activity_multiplier
        )
        num_days = int(np.ceil(total_activity_time_hr / max_activity_hours))
        print(
            f"ℹ️ Total travel time: {self.route_info['total_travel_time_hr']:.2f} hrs."
        )
        print(f"ℹ️ Estimated total activity time: {total_activity_time_hr:.2f} hrs.")
        print(f"ℹ️ Calculated itinerary days: {num_days}")

        # 3. Plan daily stops and identify stay points
        daily_plan = {}
        stay_points = []

        ordered_df = self.route_info["ordered_df"]
        perm = self.route_info["permutation"]
        dur_matrix = self.route_info["duration_matrix"]

        day_counter = 1
        current_day_activity_time_sec = 0
        daily_plan[f"Day {day_counter}"] = {
            "stops": [ordered_df.index[0]],
            "travel_time_hr": 0,
        }

        for i in range(len(perm)):
            start_node_idx = perm[i]
            # Connect to next point or loop back to start on the last leg
            end_node_idx = perm[i + 1] if i + 1 < len(perm) else perm[0]

            leg_travel_time_sec = dur_matrix[start_node_idx][end_node_idx]
            leg_activity_time_sec = leg_travel_time_sec * activity_multiplier

            if (
                current_day_activity_time_sec + leg_activity_time_sec
                > max_activity_hours * 3600
            ):
                # End of the day. Stay at the current location.
                stay_location_name = ordered_df.index[i]
                stay_points.append(stay_location_name)

                # Start a new day
                day_counter += 1
                current_day_activity_time_sec = leg_activity_time_sec
                daily_plan[f"Day {day_counter}"] = {
                    "stops": [
                        ordered_df.index[i],
                        ordered_df.iloc[i + 1 if i + 1 < len(perm) else 0].name,
                    ],
                    "travel_time_hr": leg_travel_time_sec / 3600,
                }
            else:
                # Continue the current day
                current_day_activity_time_sec += leg_activity_time_sec
                next_stop_name = ordered_df.iloc[i + 1 if i + 1 < len(perm) else 0].name
                if next_stop_name not in daily_plan[f"Day {day_counter}"]["stops"]:
                    daily_plan[f"Day {day_counter}"]["stops"].append(next_stop_name)
                daily_plan[f"Day {day_counter}"]["travel_time_hr"] += (
                    leg_travel_time_sec / 3600
                )

        # 4. Find suggested stays for each stay point
        suggested_stays = {}
        for location_name in stay_points:
            coords = ordered_df.loc[location_name, ["latitude", "longitude"]].to_list()
            suggested_stays[location_name] = self._find_nearby_stays(
                coords, stay_search_radius_km
            )

        print("✅ Daily plan and stay points identified.")

        return {
            "route": ordered_df.index.tolist() + [ordered_df.index[0]],
            "total_days": num_days,
            "total_distance_km": self.route_info["total_distance_km"],
            "daily_plan": daily_plan,
            "suggested_stays_per_location": suggested_stays,
        }


class CostCalculator:
    """Calculates the approximate cost of a generated itinerary."""

    def __init__(
        self,
        cost_per_km,
        food_cost_per_person_per_day,
        activity_charge_per_person_per_stop,
    ):
        """
        Initializes the cost calculator with cost parameters.
        """
        self.cost_per_km = cost_per_km
        self.food_cost = food_cost_per_person_per_day
        self.activity_charge = activity_charge_per_person_per_stop

    def calculate_itinerary_cost(
        self, itinerary_result, num_people, avg_stay_price_per_night
    ):
        """
        Calculates the total approximate cost.

        Args:
            itinerary_result (dict): The output from ItineraryPlanner.create_itinerary.
            num_people (int): Number of people traveling.
            avg_stay_price_per_night (float): Average price for one night's stay.

        Returns:
            dict: A dictionary with a breakdown of the costs.
        """
        if not itinerary_result:
            return None

        total_distance = itinerary_result["total_distance_km"]
        num_days = itinerary_result["total_days"]
        num_stops = len(set(itinerary_result["route"]))
        num_nights = num_days - 1  # Assuming a n-day trip has n-1 nights stay

        transport_cost = total_distance * self.cost_per_km
        stay_cost = num_nights * avg_stay_price_per_night
        food_cost = num_days * num_people * self.food_cost
        activity_cost = num_stops * num_people * self.activity_charge

        total_cost = transport_cost + stay_cost + food_cost + activity_cost

        return {
            "total_cost": round(total_cost, 2),
            "cost_per_person": round(total_cost / num_people, 2),
            "breakdown": {
                "Transport": round(transport_cost, 2),
                "Accommodation": round(stay_cost, 2),
                "Food": round(food_cost, 2),
                "Activities": round(activity_cost, 2),
            },
        }


# --- Helper Functions ---


def format_for_llm(itinerary, costs):
    """Formats the itinerary and cost data into a prompt for a generative AI."""
    if not itinerary or not costs:
        return "Could not generate itinerary data."

    prompt = f"Generate a detailed, day-by-day travel itinerary for {itinerary['total_days']} days "
    prompt += f"for a trip covering the following locations: {', '.join(itinerary['route'][:-1])}.\n"
    prompt += f"The total trip distance is approximately {itinerary['total_distance_km']:.0f} km.\n"
    prompt += f"The total estimated cost is ₹{costs['total_cost']:.2f} (₹{costs['cost_per_person']:.2f} per person).\n\n"

    for day, plan in itinerary["daily_plan"].items():
        prompt += f"**{day}:**\n"
        stops_str = " -> ".join(plan["stops"])
        prompt += f"- Route: {stops_str}\n"
        prompt += f"- Estimated Travel Time: {plan['travel_time_hr']:.2f} hours.\n"

        # Suggest a stay location
        last_stop_of_day = plan["stops"][-1]
        if last_stop_of_day in itinerary["suggested_stays_per_location"]:
            prompt += f"- Overnight Stay At: {last_stop_of_day}\n"

    prompt += "\nBased on this structured data, please write a descriptive and engaging travel plan. "
    prompt += "Suggest what travelers might see or do at each stop. Be creative."

    return prompt


# --- Main Execution Logic ---

if __name__ == "__main__":
    # --- Step 1: Define Your Trip ---

    # These names must exactly match a 'Location Name' in your locations CSV file.
    # The first location is treated as the starting and ending point.
    ANCHOR_POINTS = [
        "Itanagar",  # Start and End Point
        "Tawang Monastery",
        "Tawang War Memorial",
        "Bomdila Monastery",
        "Ziro Valley",
        "Bhalukpong",
        "Gorsam Chorten",
    ]

    # File paths for your data
    LOCATIONS_FILE = "data/enriched_locations.csv"
    STAYS_FILE = "data/stay_locations.csv"  # Create this file

    # --- Step 2: Configure Itinerary and Cost Parameters ---

    # Itinerary planning
    DAILY_ACTIVITY_HOURS = 8.0  # Max hours per day for driving + activities
    ACTIVITY_TIME_MULTIPLIER = 1  # Total activity time = travel time * this multiplier

    # Cost calculation
    TRAVELERS = 1
    COST_PER_KM = 15.0  # e.g., for a taxi or fuel
    AVG_STAY_PRICE = 2500.0  # Per night for all travelers
    FOOD_COST_PER_DAY = 800.0  # Per person
    ACTIVITY_CHARGE_PER_STOP = 100.0  # Per person

    # --- Step 3: Run the Planner and Calculator ---

    # Initialize main components
    data_manager = DataManager(
        locations_filepath=LOCATIONS_FILE, stays_filepath=STAYS_FILE
    )
    osrm_handler = OSRMHandler(base_url=OSRM_BASE_URL)

    # Load data
    locations_data = data_manager.load_locations()
    stays_data = data_manager.load_stays()

    if locations_data is not None:
        # Create itinerary
        planner = ItineraryPlanner(
            ANCHOR_POINTS, locations_data, stays_data, osrm_handler
        )
        itinerary = planner.create_itinerary(
            max_activity_hours=DAILY_ACTIVITY_HOURS,
            activity_multiplier=ACTIVITY_TIME_MULTIPLIER,
        )

        if itinerary:
            print("\n" + "=" * 50)
            print("🎉 ITINERARY SUCCESSFULLY CREATED 🎉")
            print("=" * 50)
            print(
                f"\n**Optimized Route ({itinerary['total_distance_km']:.2f} km):**\n{' -> '.join(itinerary['route'])}"
            )
            print(f"\n**Total Days:** {itinerary['total_days']}")

            print("\n**Daily Plan:**")
            for day, plan in itinerary["daily_plan"].items():
                print(
                    f"  - {day}: {' -> '.join(plan['stops'])} ({plan['travel_time_hr']:.2f} hrs travel)"
                )

            if itinerary["suggested_stays_per_location"]:
                print("\n**Suggested Stay Locations (with nearby options):**")
                for location, stays in itinerary[
                    "suggested_stays_per_location"
                ].items():
                    print(
                        f"  - Night at {location}: Found {len(stays)} options nearby."
                    )
                    # Print top 3 options
                    for stay in stays[:3]:
                        print(
                            f"    - {stay['name']} (Avg. Price: ₹{stay['avg_price']})"
                        )
            else:
                print("\n**Suggested Stay Locations:** No stay data loaded or found.")

            # Calculate cost
            cost_calculator = CostCalculator(
                cost_per_km=COST_PER_KM,
                food_cost_per_person_per_day=FOOD_COST_PER_DAY,
                activity_charge_per_person_per_stop=ACTIVITY_CHARGE_PER_STOP,
            )
            costs = cost_calculator.calculate_itinerary_cost(
                itinerary, TRAVELERS, AVG_STAY_PRICE
            )

            print("\n**Estimated Trip Cost:**")
            print(json.dumps(costs, indent=4))

            # --- Step 4: Prepare prompt for a Large Language Model (e.g., Ollama) ---
            llm_prompt = format_for_llm(itinerary, costs)
            print("\n" + "=" * 50)
            print("🤖 PROMPT FOR GENERATIVE AI (OLLAMA) 🤖")
            print("=" * 50)
            print(llm_prompt)

            itinerary = {"costs": costs, "itinerary": itinerary}
            with open("itinerary_output.json", "w") as f:
                json.dump(itinerary, f, indent=2)
    else:
        print("\nCould not proceed due to data loading errors.")
