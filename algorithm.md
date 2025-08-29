
def create_itinerary()

1. Get list of anchor points [Pick from list]
    anchors = get_anchors() -> List[(latitude, Longitude)]
2. Calculate total distance
    route = get_tsp_path(anchors)
    travel_distance = get_distance_from_route(route)
3. Set maximum activity time (drive + visit) = 9 hrs
    Calculate no of days in itinerary using formula (distance * 2.5 / maximum activity time)
    days = get_itinerary_days(travel_distance, maxium_activity_time, multiplier=2.5) 
4. Calculate position of stay along the route
    stay_points = get_stay_points(days, route)
    suggested_stays_per_location = find_stays(stay_points, stay_dataset)
    4.1 Find staylocations in radius 10km [configurable]

    inroute_visits_stops = get_stops_along_route(route, waypoints)
    return route, days, suggested_stays_per_location, inroute_visits_stops

def calculate_itinerary_cost(route, days, suggested_stays_per_location, stay_price_avg)

    Set cost per km in region. This will give the total cost in driving.
    From the stays, calculate the stay prices.
    Add a cover charge per person of 100 per stop.

    return approx_cost

Feed the result to ollama generate to create a itinerary

Choose travel mode
1. Relax - ample time per visit, low maximum driving distance
2. Tight - cover main anchor points only
3. Balanced - Cover anchor points, visits along the route