import unittest
from urllib.parse import parse_qs, urlsplit

from ecs_scheduler.client import EcsApiError, EcsClient, EcsError


class FakeResponse:
    def __init__(self, status_code: int, payload: object) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> object:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.calls: list[dict] = []

    def request(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)

    def close(self) -> None:
        pass


class ClientTests(unittest.TestCase):
    def _client(self, responses: list[FakeResponse]) -> tuple[EcsClient, FakeSession]:
        session = FakeSession(responses)
        client = EcsClient(
            access_key_id="AK",
            access_key_secret="SK",
            region_id="ap-northeast-1",
            session=session,
        )
        return client, session

    def test_describe_status_extracts_instance_status(self) -> None:
        client, session = self._client(
            [
                FakeResponse(
                    200,
                    {
                        "RequestId": "request-1",
                        "InstanceStatuses": {
                            "InstanceStatus": [
                                {"InstanceId": "i-test", "Status": "Running"}
                            ]
                        },
                    },
                )
            ]
        )
        status = client.describe_status("i-test")

        self.assertEqual(status, "Running")
        self.assertEqual(len(session.calls), 1)
        parsed = parse_qs(urlsplit(session.calls[0]["url"]).query)
        self.assertEqual(parsed["InstanceId.1"], ["i-test"])
        self.assertEqual(parsed["RegionId"], ["ap-northeast-1"])
        self.assertEqual(session.calls[0]["method"], "POST")
        self.assertNotIn("data", session.calls[0])

    def test_describe_status_raises_when_instance_is_missing(self) -> None:
        client, _ = self._client(
            [FakeResponse(200, {"InstanceStatuses": {"InstanceStatus": []}})]
        )
        with self.assertRaisesRegex(EcsError, "未返回实例"):
            client.describe_status("i-missing")

    def test_api_error_contains_request_id_and_code(self) -> None:
        client, _ = self._client(
            [
                FakeResponse(
                    400,
                    {
                        "Code": "InvalidInstance.NotFound",
                        "Message": "instance not found",
                        "RequestId": "request-error",
                    },
                )
            ]
        )
        with self.assertRaises(EcsApiError) as context:
            client.start_instance("i-missing")

        error = context.exception
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.code, "InvalidInstance.NotFound")
        self.assertEqual(error.request_id, "request-error")

    def test_start_and_stop_parameter_names(self) -> None:
        client, session = self._client(
            [
                FakeResponse(200, {"RequestId": "start-id"}),
                FakeResponse(200, {"RequestId": "stop-id"}),
            ]
        )
        self.assertEqual(client.start_instance("i-test"), "start-id")
        self.assertEqual(
            client.stop_instance(
                "i-test",
                force=True,
                mode="StopCharging",
            ),
            "stop-id",
        )

        start_params = parse_qs(urlsplit(session.calls[0]["url"]).query)
        stop_params = parse_qs(urlsplit(session.calls[1]["url"]).query)
        self.assertEqual(start_params["InstanceId"], ["i-test"])
        self.assertNotIn("RegionId", start_params)
        self.assertEqual(stop_params["ForceStop"], ["true"])
        self.assertEqual(stop_params["StoppedMode"], ["StopCharging"])


if __name__ == "__main__":
    unittest.main()
