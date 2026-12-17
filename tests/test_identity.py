import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from server.identity import ISSUER, verify_identity


def test_validation():
    key = rsa.generate_private_key(65537, 2048)
    pub = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwks = {"keys": [dict(pub, kid="example", alg="RS256")]}
    now = int(time.time())
    claims = dict(
        iss=ISSUER,
        sub="123",
        aud="9911",
        iat=now,
        exp=now + 120,
        phone_number="5511900000000",
        phone_number_verified=True,
    )

    def validate(**overrides):
        token = jwt.encode(
            {**claims, **overrides}, key, algorithm="RS256", headers={"kid": "example"}
        )
        return verify_identity(token, jwks, "9911")

    assert validate() == "+5511900000000"
    for bad in (
        dict(aud="wrong"),
        dict(iss="https://example.net"),
        dict(exp=now - 30),
        dict(phone_number_verified=False),
        dict(phone_number="wrong"),
    ):
        with pytest.raises((jwt.PyJWTError, ValueError)):
            validate(**bad)
