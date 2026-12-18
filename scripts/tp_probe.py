"""One-off check of the SerpApi account (plan, searches left) and one live Google Flights search.
Reads SERPAPI_KEY from the environment and never prints it."""
import os, json, requests

K = os.environ["SERPAPI_KEY"]
acc = requests.get("https://serpapi.com/account.json", params={"api_key": K}, timeout=20).json()
print("ACCOUNT", {k: acc.get(k) for k in ("plan_id", "plan_name", "plan_monthly_price", "searches_per_month",
                                           "plan_searches_left", "extra_credits", "total_searches_left",
                                           "this_month_usage", "account_rate_limit_per_hour")})
r = requests.get("https://serpapi.com/search.json", timeout=60, params=dict(
    engine="google_flights", departure_id="KTW", arrival_id="DTM", outbound_date="2027-02-05",
    return_date="2027-02-07", type=1, stops=1, adults=2, currency="PLN", hl="pl", gl="pl", api_key=K))
d = r.json()
print("HTTP", r.status_code, d.get("error"))
for f in (d.get("best_flights") or []) + (d.get("other_flights") or []):
    print("FLIGHT", f.get("price"), f.get("type"), [(s.get("airline"), s.get("flight_number"),
          s["departure_airport"].get("time"), s["arrival_airport"].get("time")) for s in f.get("flights", [])],
          "token" if f.get("departure_token") else "")
print("INSIGHTS", d.get("price_insights"))
print("KEYS", list(d.keys()))
