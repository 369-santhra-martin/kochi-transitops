import unittest

from fastapi.testclient import TestClient

from backend.api import create_app


class API(unittest.TestCase):
    def test_workflow(self):
        with TestClient(create_app(":memory:")) as c:

            def post(path, **args):
                return c.post(
                    "/api/" + path, json=args, headers={"X-Transit": "console"}
                )

            self.assertEqual(c.post("/api/control", json={}).status_code, 403)
            self.assertEqual(post("control", speed=3, profile="bad").status_code, 422)
            data = post("control", profile="mixed", speed=0).json()
            self.assertEqual(data["state"]["offset"], sum(data["counts"].values()))
            i = data["incidents"][0]["id"]
            self.assertEqual(
                post("investigate", question="why", incident=i).json()["mode"],
                "offline rules",
            )
            self.assertEqual(post("investigate", question="  ").status_code, 422)
            self.assertEqual(
                post("approve", incident=i, approved=False).status_code, 422
            )
            self.assertEqual(
                post("approve", incident=i, approved=True).status_code, 200
            )
            self.assertEqual(
                post("approve", incident=i, approved=True).status_code, 409
            )
            self.assertEqual(
                post("approve", offset=data["state"]["offset"], approved=True).json()[
                    "pending"
                ],
                0,
            )
            self.assertEqual(
                c.get("/api/state").json()["gold"], data["gold"] + data["pending"]
            )
