"""FR-G01: the details of a claim's photos. The photo itself never reaches the server."""

from concurrent.futures import ThreadPoolExecutor

import pytest

pytestmark = pytest.mark.db

CLAIM = "CLM-S-0001"
URL = f"/api/v1/claims/{CLAIM}/photos"
PHOTO = {
    "file_name": "front bumper.jpg",
    "media_type": "image/jpeg",
    "size_bytes": 2_345_678,
    "sha256": "a" * 64,
    "caption": "Damage at the front",
}


@pytest.fixture(autouse=True)
def remove_photos(prepared_db):
    yield
    with prepared_db.connect("admin") as admin:
        admin.execute("DELETE FROM claim_photos")


@pytest.fixture
def add(client, handler_headers):
    def post(url: str = URL, **changes):
        return client.post(url, headers=handler_headers, json={**PHOTO, **changes})

    return post


@pytest.fixture
def saved(client, handler_headers):
    def read() -> list[dict]:
        response = client.get(URL, headers=handler_headers)
        assert response.status_code == 200, response.text
        return response.json()["items"]

    return read


def number(n: int) -> str:
    """A checksum that no other number has."""
    return f"{n:064x}"


def test_details_are_saved_and_listed_oldest_first(add, saved) -> None:
    assert saved() == []
    first = add()
    assert first.status_code == 201, first.text
    second = add(sha256=number(2), media_type="image/webp", caption="  ")
    assert second.json()["items"] == saved()
    one, two = saved()
    assert {name: one[name] for name in PHOTO} == PHOTO
    assert one["added_by"] == "handler1"
    assert (two["media_type"], two["caption"]) == ("image/webp", None)


def test_the_history_has_who_added_what_and_the_claim_stays_as_it_is(
    client, handler_headers, add
) -> None:
    url = f"/api/v1/claims/{CLAIM}"
    before = client.get(url, headers=handler_headers).json()
    photo_id = add().json()["items"][0]["id"]
    entry = client.get(f"{url}/audit", headers=handler_headers).json()["items"][0]
    assert (entry["action"], entry["actor"]) == ("PHOTO_DETAILS_ADDED", "handler1")
    assert (entry["before"], entry["after"]) == (None, {"photo_id": photo_id, **PHOTO})
    assert entry["request_id"]
    assert client.get(url, headers=handler_headers).json() == before


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("media_type", "image/gif"),
        ("media_type", "image/svg+xml"),
        ("size_bytes", 0),
        ("size_bytes", 10 * 1024 * 1024 + 1),
        ("size_bytes", "100"),
        ("sha256", "A" * 64),
        ("sha256", "a" * 63),
        ("file_name", "  "),
        ("file_name", "x" * 256),
        ("file_name", "../../etc/passwd"),
        ("file_name", "C:\\photo.jpg"),
        ("file_name", "photo\n.jpg"),
        ("file_name", "photo\u202egpj.exe"),
        ("caption", "x" * 201),
        ("caption", "a\x00b"),
        ("content", "/9j/4AAQSkZJRg=="),  # the file itself is refused
    ],
)
def test_other_values_are_refused(add, saved, field, value) -> None:
    response = add(**{field: value})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["details"][0]["field"] == f"body.{field}"
    assert saved() == []


def test_the_largest_photo_and_a_name_in_another_script_are_accepted(add) -> None:
    assert add(size_bytes=10 * 1024 * 1024, file_name="दुर्घटना 1.png").status_code == 201


def test_a_photo_counts_once_per_claim(add, saved) -> None:
    assert add().status_code == 201
    again = add(file_name="copy.jpg")
    assert (again.status_code, again.json()["error"]["message"]) == (
        409,
        "This photo is already on the claim",
    )
    assert len(saved()) == 1
    assert add("/api/v1/claims/CLM-S-0002/photos").status_code == 201  # another claim


def test_the_eleventh_photo_is_refused(add, saved) -> None:
    for n in range(10):
        assert add(sha256=number(n)).status_code == 201
    eleventh = add(sha256=number(10))
    assert eleventh.status_code == 409
    assert eleventh.json()["error"]["message"] == "A claim can have at most 10 photos"
    assert len(saved()) == 10


def test_requests_at_the_same_moment_cannot_pass_the_limit(add, saved) -> None:
    for n in range(8):
        add(sha256=number(n))
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda n: add(sha256=number(n)).status_code, (20, 20, 21, 22)))
    assert sorted(answers) == [201, 201, 409, 409]
    assert len(saved()) == 10


def test_an_unknown_claim_is_404(client, handler_headers, add) -> None:
    url = "/api/v1/claims/CLM-NONE/photos"
    assert add(url).status_code == 404
    assert client.get(url, headers=handler_headers).status_code == 404


def test_photos_can_be_added_after_a_decision(client, leader_headers, propose, add) -> None:
    approval = f"/api/v1/recommendations/{propose(CLAIM, 'REQUEST_INFO')}/approve"
    assert client.post(approval, headers=leader_headers, json={}).status_code == 200
    assert add().status_code == 201
