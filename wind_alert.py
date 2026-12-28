"""Push a phone alert when the average wind at one point is above a threshold."""
import json
import os
import urllib.request

LAT, LON = 47.02492, -92.15331   # 47°01'29.7"N 92°09'11.9"W
THRESHOLD_KN = 9.0
QUIET_HOURS = 3                  # at most one alert per this many hours
# Opens when you tap the alert. Replace with the share link for your own spot.
SPOT_URL = "https://windy.app"
TOPIC = os.environ["NTFY_TOPIC"]

URL = (
    "https://api.open-meteo.com/v1/forecast"
    f"?latitude={LAT}&longitude={LON}"
    "&minutely_15=wind_speed_10m,wind_gusts_10m,wind_direction_10m"
    "&past_minutely_15=4&forecast_minutely_15=0&wind_speed_unit=kn"
)


def get(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode()


def main():
    data = json.loads(get(URL))["minutely_15"]
    speeds = [s for s in data["wind_speed_10m"][-4:] if s is not None]
    if len(speeds) < 4:
        raise SystemExit("Not enough wind data")

    average = sum(speeds) / len(speeds)
    print(f"1-hour average: {average:.1f} kn")
    if os.environ.get("TEST") != "true":
        if average <= THRESHOLD_KN:
            return
        # Any message still in this window means we already alerted.
        if get(f"https://ntfy.sh/{TOPIC}/json?poll=1&since={QUIET_HOURS}h").strip():
            print("Alerted recently, staying quiet")
            return

    gust = data["wind_gusts_10m"][-1]
    direction = data["wind_direction_10m"][-1]
    message = (
        f"Wind averaging {average:.1f} kn over the past hour. "
        f"Gusts {gust} kn, from {direction}°."
    )
    request = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}",
        data=message.encode(),
        headers={"Title": "Wind alert", "Click": SPOT_URL},
    )
    urllib.request.urlopen(request, timeout=30)
    print("Alert sent")


if __name__ == "__main__":
    main()
