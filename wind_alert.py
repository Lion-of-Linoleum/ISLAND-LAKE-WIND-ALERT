"""Push a phone alert when the average wind at one point is above a threshold."""
import json
import os
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

LAT, LON = 47.02492, -92.15331   # 47°01'29.7"N 92°09'11.9"W
THRESHOLD_KN = 9.0
HOURS_BEFORE_SUNSET = 2          # no alerts this close to sunset or later
QUIET_HOURS = 3                  # at most one alert per this many hours
# Opens when you tap the alert. Replace with the share link for your own spot.
SPOT_URL = "https://windy.app/poi/47.025048656341106/-92.14760273201892"
TOPIC = os.environ["NTFY_TOPIC"]

URL = (
    "https://api.open-meteo.com/v1/forecast"
    f"?latitude={LAT}&longitude={LON}"
    "&minutely_15=wind_speed_10m,wind_gusts_10m,wind_direction_10m"
    "&past_minutely_15=4&forecast_minutely_15=0&wind_speed_unit=kn"
    "&hourly=wind_speed_10m&daily=sunrise,sunset&forecast_days=2"
    "&timezone=America%2FChicago&timeformat=unixtime"
)


def get(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode()


def local(t, fmt):
    return datetime.fromtimestamp(t, ZoneInfo("America/Chicago")).strftime(fmt)


def alerted(title, hours):
    """True if a message with this title went out in the last few hours."""
    lines = get(f"https://ntfy.sh/{TOPIC}/json?poll=1&since={hours}h").splitlines()
    return any(json.loads(line).get("title") == title for line in lines if line)


def send(title, message):
    request = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}",
        data=message.encode(),
        headers={"Title": title, "Click": SPOT_URL},
    )
    urllib.request.urlopen(request, timeout=30)
    print(f"Sent: {title}")


def cardinal(degrees):
    """Compass point the wind is coming from."""
    points = "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()
    return points[int(degrees / 22.5 + 0.5) % 16]


def outlook(forecast):
    """Average wind for each hour in the alert window, today and tomorrow."""
    times = forecast["hourly"]["time"]
    speeds = forecast["hourly"]["wind_speed_10m"]
    daily = forecast["daily"]
    lines = []
    for sunrise, sunset in zip(daily["sunrise"], daily["sunset"]):
        end = sunset - HOURS_BEFORE_SUNSET * 3600
        hours = []
        for t, first, last in zip(times, speeds, speeds[1:]):
            if t + 3600 > max(sunrise, time.time()) and t < end and None not in (first, last):
                # An hour's average is the mean of its start and end values.
                hours.append(f"{local(t, '%-I %p')}: {(first + last) / 2:.0f} kn")
        if hours:
            lines += [local(sunrise, "%A"), *hours]
    return "\n".join(lines)


def main():
    forecast = json.loads(get(URL))
    data = forecast["minutely_15"]
    speeds = [s for s in data["wind_speed_10m"][-4:] if s is not None]
    if len(speeds) < 4:
        raise SystemExit("Not enough wind data")

    average = sum(speeds) / len(speeds)
    print(f"1-hour average: {average:.1f} kn")

    test = os.environ.get("TEST") == "true"
    now = time.time()
    sunrise = forecast["daily"]["sunrise"][0]
    cutoff = forecast["daily"]["sunset"][0] - HOURS_BEFORE_SUNSET * 3600
    if not test and not sunrise <= now <= cutoff:
        print("Outside alert hours")
        return

    # Forecast heads-up: once, in the first 3 hours after sunrise.
    if test or (now <= sunrise + 3 * 3600 and not alerted("Wind forecast", 4)):
        send("Wind forecast", outlook(forecast))

    # Live alert.
    if test or (average > THRESHOLD_KN and not alerted("Wind alert", QUIET_HOURS)):
        gust = data["wind_gusts_10m"][-1]
        direction = data["wind_direction_10m"][-1]
        send("Wind alert",
             f"Wind averaging {average:.1f} kn over the past hour. "
             f"Gusts {gust} kn, from the {cardinal(direction)}.")


if __name__ == "__main__":
    main()
