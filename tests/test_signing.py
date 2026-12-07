import unittest
from datetime import UTC, datetime

from ecs_scheduler.signing import EMPTY_BODY_SHA256, sign_v3_request


class SigningTests(unittest.TestCase):
    def test_known_canonical_request_and_signature(self) -> None:
        request = sign_v3_request(
            access_key_id="TEST_AK",
            access_key_secret="test-secret",
            action="DescribeInstanceStatus",
            parameters={
                "RegionId": "cn-shanghai",
                "PageNumber": "1",
                "PageSize": "10",
                "InstanceId.1": "i-xxxxxxxxxxxxxxxxxxxx",
            },
            region_id="cn-shanghai",
            request_time=datetime(2026, 1, 15, 12, 34, 56, tzinfo=UTC),
            nonce="00112233445566778899aabbccddeeff",
        )

        expected_query = (
            "InstanceId.1=i-xxxxxxxxxxxxxxxxxxxx"
            "&PageNumber=1&PageSize=10&RegionId=cn-shanghai"
        )
        expected_canonical_request = (
            "POST\n"
            "/\n"
            f"{expected_query}\n"
            "host:ecs.cn-shanghai.aliyuncs.com\n"
            "x-acs-action:DescribeInstanceStatus\n"
            f"x-acs-content-sha256:{EMPTY_BODY_SHA256}\n"
            "x-acs-date:2026-01-15T12:34:56Z\n"
            "x-acs-signature-nonce:00112233445566778899aabbccddeeff\n"
            "x-acs-version:2014-05-26\n"
            "\n"
            "host;x-acs-action;x-acs-content-sha256;x-acs-date;"
            "x-acs-signature-nonce;x-acs-version\n"
            f"{EMPTY_BODY_SHA256}"
        )

        self.assertEqual(request.canonical_query, expected_query)
        self.assertEqual(request.canonical_request, expected_canonical_request)
        self.assertEqual(
            request.signature,
            "891ddc17b2f3aa3be2e5dba19273a1b3b3c3b331dc6951a5a53c30e9880ff3a7",
        )
        self.assertTrue(
            request.headers["Authorization"].endswith(
                "Signature=891ddc17b2f3aa3be2e5dba19273a1b3b3c3b331dc6951a5a53c30e9880ff3a7"
            )
        )
        self.assertEqual(request.headers["Host"], "ecs.cn-shanghai.aliyuncs.com")
        self.assertEqual(request.headers["x-acs-version"], "2014-05-26")
        self.assertEqual(
            request.url,
            "https://ecs.cn-shanghai.aliyuncs.com/?" + expected_query,
        )

    def test_query_values_use_rfc3986_encoding(self) -> None:
        request = sign_v3_request(
            access_key_id="AK",
            access_key_secret="SK",
            action="TestAction",
            parameters={"Z": "a b/c", "A": "~!_*'()"},
            region_id="cn-hangzhou",
            request_time=datetime(2026, 1, 1, tzinfo=UTC),
            nonce="nonce",
        )
        self.assertEqual(
            request.canonical_query,
            "A=~%21_%2A%27%28%29&Z=a%20b%2Fc",
        )


if __name__ == "__main__":
    unittest.main()
