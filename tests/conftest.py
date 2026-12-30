# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import uuid
from collections.abc import Iterator
from pathlib import Path

import boto3
import pytest
from moto.server import ThreadedMotoServer
from upath import UPath

pytest_plugins = ["pytester"]

AWS_TEST_ACCESS_KEY_ID = "testing"
AWS_TEST_SECRET_ACCESS_KEY = "testing"


@pytest.fixture
def tmp_upath(tmp_path: Path) -> UPath:
    """Provide a temporary directory as a UPath."""
    return UPath(tmp_path)


@pytest.fixture(scope="session", autouse=True)
def _isolate_from_local_aws_config() -> Iterator[None]:
    """Avoid botocore consulting machine-local AWS profiles, config or credentials.

    Some developer machines have AWS_PROFILE/AWS_DEFAULT_PROFILE set (e.g. "primary").
    If that profile doesn't exist in the local AWS config, botocore raises
    ProfileNotFound. The tests use Moto + dummy credentials, so profiles are not needed.
    """

    # NOTE: Using pytest's monkeypatch fixture directly is not possible because this is a session-scoped fixture while
    # monkeypatch is function-scoped. Hence, we create our own MonkeyPatch instance.
    monkeypatch = pytest.MonkeyPatch()

    with monkeypatch.context() as m:
        m.delenv("AWS_PROFILE", raising=False)
        m.delenv("AWS_DEFAULT_PROFILE", raising=False)
        m.delenv("AWS_DEFAULT_REGION", raising=False)
        m.delenv("AWS_REGION", raising=False)
        m.delenv("AWS_CONFIG_FILE", raising=False)
        m.delenv("AWS_SHARED_CREDENTIALS_FILE", raising=False)
        m.delenv("AWS_SESSION_TOKEN", raising=False)

        # Ensure nested pytest runs (via pytester) have credentials available for s3fs.
        m.setenv("AWS_ACCESS_KEY_ID", AWS_TEST_ACCESS_KEY_ID)
        m.setenv("AWS_SECRET_ACCESS_KEY", AWS_TEST_SECRET_ACCESS_KEY)

        # Prevent attempts to fetch credentials from the EC2/ECS metadata services.
        m.setenv("AWS_EC2_METADATA_DISABLED", "true")

        yield


@pytest.fixture(scope="session")
def s3_server() -> Iterator[str]:
    # Note: pass `port=0` to get a random free port. Bind to the loopback address as
    # clients cannot connect to the default `0.0.0.0` on Windows.
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0)
    server.start()
    host, port = server.get_host_and_port()
    yield f"http://{host}:{port}"
    server.stop()


@pytest.fixture(scope="session")
def s3_bucket(s3_server: str) -> UPath:
    client = boto3.client(
        "s3",
        endpoint_url=s3_server,
        aws_access_key_id=AWS_TEST_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_TEST_SECRET_ACCESS_KEY,
    )
    client.create_bucket(Bucket="test")
    return UPath("s3://test")


@pytest.fixture()
def s3_tmp_path(
    s3_server: str, s3_bucket: UPath, monkeypatch: pytest.MonkeyPatch
) -> UPath:
    monkeypatch.setenv("AWS_ENDPOINT_URL", s3_server)

    return s3_bucket / str(uuid.uuid4())
