"""Load test for the read-heavy endpoints. See loadtest/README.md."""

import random

from locust import HttpUser, between, task

CITIES = ["Blacksburg", "Roanoke", "Salem", "Christiansburg", "Radford", "Lynchburg", "Richmond", "Norfolk"]
CATEGORIES = ["Music", "Sports", "Arts & Theatre", "Rock", "Jazz", "Comedy"]


class Browser(HttpUser):
    wait_time = between(0.05, 0.2)

    def on_start(self):
        page = self.client.get("/api/events", params={"limit": 100}, name="setup").json()
        self.event_ids = [e["id"] for e in page["items"]] or [1]
        movies = self.client.get("/api/movies", params={"limit": 20}, name="setup").json()
        self.movie_ids = [m["id"] for m in movies["items"]] or [1]

    @task(4)
    def search_by_city_sorted_by_price(self):
        self.client.get("/api/events", params={"city": random.choice(CITIES), "sort": "price"}, name="search: city + price sort")

    @task(3)
    def search_by_category_and_budget(self):
        params = {"category": random.choice(CATEGORIES), "max_price": random.choice([20, 40, 80])}
        self.client.get("/api/events", params=params, name="search: category + max_price")

    @task(2)
    def search_upcoming(self):
        self.client.get("/api/events", params={"offset": random.randint(0, 200)}, name="search: upcoming page")

    @task(3)
    def event_detail(self):
        self.client.get(f"/api/events/{random.choice(self.event_ids)}", name="event detail")

    @task(3)
    def cheapest_event(self):
        self.client.get(f"/api/cheapest/events/{random.choice(self.event_ids)}", name="cheapest: event")

    @task(1)
    def cheapest_movie(self):
        params = {"lat": 37.2296, "lon": -80.4139, "radius_miles": 50}
        self.client.get(f"/api/cheapest/movies/{random.choice(self.movie_ids)}", params=params, name="cheapest: movie")
