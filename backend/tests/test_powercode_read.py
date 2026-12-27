"""Synthetic owner-observed V2 authentication and isolated TLS only."""
import base64
from dataclasses import replace
import ssl
import httpx
from pydantic import SecretStr
import pytest
from app.customers.powercode_read import PinnedHTTPS, PowercodeReader, private_address, version2_authorization
from app.integrations.read_only import IntegrationFailure, POWERCODE_READ_PATHS, ReadPolicy

BASE = "https://powercode.synthetic.invalid:444"
ADDRESS = "192.0.2.80"
KEY = "synthetic-powercode-v2-key-only"


def policy(**kwargs):
    return replace(ReadPolicy(BASE, (BASE,), POWERCODE_READ_PATHS, True, True), **kwargs)


def reader(handler, **kwargs):
    return PowercodeReader(policy(), SecretStr(KEY), address=ADDRESS,
        approved_addresses=(ADDRESS,), transport=httpx.MockTransport(handler),
        sleep=lambda _: None, **kwargs)


def test_v2_key_alone_not_generic_basic_and_secret_repr(caplog):
    seen = []
    def handle(req):
        header = req.headers["Authorization"]
        assert base64.b64decode(header.split(" ")[1]) == KEY.encode()
        assert header != "Basic " + base64.b64encode((KEY + ":").encode()).decode()
        seen.append(req.url.path)
        return httpx.Response(200, json={"Success": True, "Response": []})
    with reader(handle) as client:
        assert client.payload("/uapi/customer/byStatus", params={"status": "Active"}) == []
        assert KEY not in repr(client.client.headers)
    assert seen == ["/uapi/customer/byStatus"] and KEY not in caplog.text


@pytest.mark.parametrize("value", ["", "bad\nkey", "bad\rkey", "bad key", "ü", "x" * 3001])
def test_invalid_key_rejected_without_echo(value):
    with pytest.raises(IntegrationFailure) as error:
        version2_authorization(SecretStr(value))
    assert str(error.value) == "configuration_invalid"


@pytest.mark.parametrize("path,params", [
    ("/uapi/customer/byStatus", {}),
    ("/uapi/customer/byStatus", {"status": "Cancelled"}),
    ("/uapi/customer/customers", {"status": "Active", "key": KEY}),
    ("/uapi/customer/equipment/equipment", {"customerID": True}),
    ("/uapi/customer/equipment/equipment", {"customerID": "../1"}),
    ("/uapi/tickets/tickets", {"_page": 0, "_pageSize": 100}),
    ("/uapi/tickets/tickets", {"_page": 1, "_pageSize": 101}),
    ("/uapi/tickets/tickets", {"_page": 1, "_pageSize": 100, "updatedSince": "unverified"}),
    ("/uapi/equipment/equipments", {"command": "reload"}),
    ("/uapi/customer/delete", {}),
])
def test_closed_method_path_parameter_allowlist(path, params):
    with reader(lambda _: pytest.fail("Unauthorized request")) as client:
        with pytest.raises(IntegrationFailure, match="operation_denied"):
            client.payload(path, params=params)
        with pytest.raises(IntegrationFailure, match="operation_denied"):
            client.request("/uapi/network/sites", method="POST")


def test_all_six_owner_observed_reads_and_request_budget():
    params = {"/uapi/customer/byStatus": {"status": "Active"},
        "/uapi/customer/customers": {"status": "Active"},
        "/uapi/customer/equipment/equipment": {"customerID": 123},
        "/uapi/tickets/tickets": {"_page": 1, "_pageSize": 100}}
    with reader(lambda _: httpx.Response(200, json={"Success": True, "Response": {}}), max_requests=6) as client:
        for path in sorted(POWERCODE_READ_PATHS):
            assert client.payload(path, params=params.get(path)) == {}
        with pytest.raises(IntegrationFailure, match="limit_exceeded"):
            client.payload("/uapi/network/sites")


@pytest.mark.parametrize("status,code,calls", [
    (401, "authentication_failed", 1), (403, "authentication_failed", 1),
    (301, "endpoint_denied", 1), (307, "endpoint_denied", 1),
    (429, "rate_limited", 3), (503, "unavailable", 3)])
def test_status_errors_sanitized_and_bounded(status, code, calls):
    seen = []
    def handler(req):
        seen.append(req)
        return httpx.Response(status, text="private-key:" + KEY,
            headers={"Location": "https://unapproved.invalid", "Retry-After": "0"})
    with reader(handler) as client:
        with pytest.raises(IntegrationFailure) as error:
            client.payload("/uapi/network/sites")
    assert str(error.value) == code and len(seen) == calls
    assert KEY not in str(error.value)


@pytest.mark.parametrize("payload,code", [
    ({"Success": False, "Error": {"ErrorMessage": KEY}}, "provider_application_failed"),
    ({"Success": 1, "Response": []}, "invalid_response"),
    ({"Response": []}, "invalid_response"), ({"Success": True}, "invalid_response"),
    ([], "invalid_response")])
def test_http200_application_failure_is_not_success(payload, code):
    with reader(lambda _: httpx.Response(200, json=payload)) as client:
        with pytest.raises(IntegrationFailure) as error:
            client.payload("/uapi/network/sites")
    assert str(error.value) == code and KEY not in str(error.value)


def test_revocation_rechecked_before_next_request():
    seen = []
    state = {"revoked": False}
    def check():
        if state["revoked"]:
            raise IntegrationFailure("disabled")
    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"Success": True, "Response": []})
    with reader(handler, authorization_check=check) as client:
        client.payload("/uapi/network/sites")
        state["revoked"] = True
        with pytest.raises(IntegrationFailure, match="disabled"):
            client.payload("/uapi/network/sites")
    assert len(seen) == 1

def test_revocation_during_response_prevents_return_of_data():
    state={"revoked":False}
    def check():
        if state["revoked"]:raise IntegrationFailure("disabled")
    def handler(req):
        state["revoked"]=True
        return httpx.Response(200,json={"Success":True,"Response":[]})
    with reader(handler,authorization_check=check) as client:
        with pytest.raises(IntegrationFailure,match="disabled"):
            client.payload("/uapi/network/sites")


@pytest.mark.parametrize("changes",[{"enabled":1},{"admin_approved":1}])
def test_native_authorization_flags_must_be_explicit_boolean_true(changes):
    with pytest.raises(IntegrationFailure,match="disabled"):
        PowercodeReader(policy(**changes),KEY,address=ADDRESS,approved_addresses=(ADDRESS,))


def test_mutated_insecure_tls_context_is_rejected_before_socket():
    context=ssl.create_default_context()
    transport=PinnedHTTPS(BASE,ADDRESS,(ADDRESS,),tls_context=context)
    context.check_hostname=False
    with httpx.Client(transport=transport) as client:
        with pytest.raises(IntegrationFailure,match="configuration_invalid"):
            client.get(BASE+"/uapi/network/sites")


@pytest.mark.parametrize("trusted,correct_name", [(True,True),(False,True),(True,False)])
def test_actual_tls_socketpair_hostname_sni_and_certificate_verification(tmp_path,monkeypatch,trusted,correct_name):
    """Actual TLS, with only connect_tcp replaced by a socketpair; no network."""
    import socket
    import threading
    from datetime import datetime,timedelta,timezone
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from httpcore._backends.sync import SyncBackend,SyncStream

    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    now=datetime.now(timezone.utc)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Synthetic Powercode TLS fixture")])
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
        .not_valid_after(now+timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("powercode.synthetic.invalid")]),critical=False)
        .sign(key,hashes.SHA256()))
    certfile,keyfile=tmp_path/"cert.pem",tmp_path/"key.pem"
    certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    keyfile.chmod(0o600)
    left,right=socket.socketpair()
    left.settimeout(3);right.settimeout(3)
    server_context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.minimum_version=ssl.TLSVersion.TLSv1_2
    server_context.load_cert_chain(certfile,keyfile)
    names=[];completed=[];errors=[]
    server_context.set_servername_callback(lambda sock,name,context:names.append(name))

    def serve():
        try:
            with right,server_context.wrap_socket(right,server_side=True) as secured:
                request=b""
                while b"\r\n\r\n" not in request:
                    data=secured.recv(8192)
                    if not data:raise ValueError("Incomplete synthetic request")
                    request+=data
                    if len(request)>16384:raise ValueError("Unbounded synthetic request")
                assert request.startswith(b"GET /uapi/network/sites HTTP/1.1\r\n")
                assert ("Authorization: "+version2_authorization(KEY)).encode().lower() in request.lower()
                body=b'{"Success":true,"Response":[]}'
                secured.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+b"\r\nConnection: close\r\n\r\n"+body)
                completed.append(True)
        except ssl.SSLError:
            if trusted and correct_name:errors.append("Unexpected fixture TLS error")
        except Exception:
            errors.append("Fixture HTTP failure")
    thread=threading.Thread(target=serve,daemon=True);thread.start()
    connections=[]
    def connect(self,host,port,timeout=None,local_address=None,socket_options=None):
        assert (host,port)==(ADDRESS,444)
        connections.append((host,port))
        return SyncStream(left)
    monkeypatch.setattr(SyncBackend,"connect_tcp",connect)
    context=ssl.create_default_context(cafile=str(certfile)) if trusted else ssl.create_default_context()
    endpoint=BASE if correct_name else "https://wrong.synthetic.invalid:444"
    try:
        with PowercodeReader(policy(base_url=endpoint,allowed_origins=(endpoint,),retries=0),
            KEY,address=ADDRESS,approved_addresses=(ADDRESS,),tls_context=context) as client:
            if trusted and correct_name:
                assert client.payload("/uapi/network/sites")==[]
            else:
                with pytest.raises(IntegrationFailure,match="unavailable"):
                    client.payload("/uapi/network/sites")
    finally:
        left.close();thread.join(timeout=5);right.close()
    assert not thread.is_alive() and not errors
    assert connections==[(ADDRESS,444)]
    assert names==["powercode.synthetic.invalid" if correct_name else "wrong.synthetic.invalid"]
    assert completed==([True] if trusted and correct_name else [])



@pytest.mark.parametrize("address,approved", [
    ("192.0.2.81", (ADDRESS,)), ("127.0.0.1", ("127.0.0.1",)),
    ("169.254.169.254", ("169.254.169.254",)), ("8.8.8.8", ("8.8.8.8",)),
    ("0.0.0.0", ("0.0.0.0",)), ("fd00::1%eth0", ("fd00::1%eth0",))])
def test_only_explicit_private_address(address, approved):
    with pytest.raises(IntegrationFailure, match="endpoint_denied"):
        private_address(address, approved)


def test_insecure_context_and_unapproved_origin_fail_closed():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    with pytest.raises(IntegrationFailure, match="configuration_invalid"):
        PinnedHTTPS(BASE, ADDRESS, (ADDRESS,), tls_context=context)
    with pytest.raises(IntegrationFailure, match="endpoint_denied"):
        PowercodeReader(policy(base_url="https://unapproved.invalid"), KEY,
            address=ADDRESS, approved_addresses=(ADDRESS,))
    with pytest.raises(IntegrationFailure, match="disabled"):
        PowercodeReader(policy(enabled=False), KEY, address=ADDRESS, approved_addresses=(ADDRESS,))


def test_pinning_preserves_original_host_sni_and_rejects_duplicate_queries():
    transport = PinnedHTTPS(BASE, ADDRESS, (ADDRESS,))
    seen = []
    transport.inner.close()
    transport.inner = httpx.MockTransport(lambda req: seen.append(req) or httpx.Response(200, json={}))
    with httpx.Client(transport=transport) as client:
        client.get(BASE + "/uapi/network/sites")
        assert seen[0].url.host == ADDRESS
        assert seen[0].headers["Host"] == "powercode.synthetic.invalid:444"
        assert seen[0].extensions["sni_hostname"] == "powercode.synthetic.invalid"
        for suffix in ["?_page=1&_page=2", "?token=secret", "?status=Active"]:
            with pytest.raises(IntegrationFailure, match="operation_denied"):
                client.get(BASE + "/uapi/network/sites" + suffix)
        with pytest.raises(IntegrationFailure, match="endpoint_denied"):
            client.get(BASE + "/uapi/network/sites", headers={"Host": "spoof.invalid"})
    assert len(seen) == 1
