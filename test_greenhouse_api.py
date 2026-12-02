import getpass
import requests

BASE = "https://greenhouse-pi.tail395a1c.ts.net"

username = input("Dashboard username: ")
password = getpass.getpass("Dashboard password: ")

with requests.Session() as session:
    response = session.post(
        f"{BASE}/login",
        data={"username": username, "password": password},
        timeout=15,
        allow_redirects=False,
    )

    print("Login HTTP status:", response.status_code)
    print("Redirect location:", response.headers.get("Location"))
    print("Session cookie received:", bool(session.cookies))

    if response.status_code in (301, 302, 303, 307, 308):
        sensor = session.get(f"{BASE}/api/sensors", timeout=15)
        print("Sensor API status:", sensor.status_code)

        if sensor.ok:
            try:
                print("Sensor data:", sensor.json())
            except ValueError:
                print("Response was not JSON.")
        else:
            print("Sensor API response:", sensor.text[:300])
    else:
        print("Login response:", response.text[:300])
