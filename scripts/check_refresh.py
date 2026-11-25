import argparse
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import httpx2

from reelshelf.schemas.auth import TokenPairResponse

BASE_URL = "http://127.0.0.1:8000/api/v1/auth"


def post(path: str, body: dict[str, str]) -> httpx2.Response:
    return httpx2.post(f"{BASE_URL}/{path}", json=body, timeout=15.0)


def expect(response: httpx2.Response, status_code: int) -> None:
    if response.status_code != status_code:
        raise RuntimeError(f"Expected HTTP {status_code}, got {response.status_code}.")


def refresh(token: str) -> httpx2.Response:
    return post("refresh", {"refresh_token": token})


def pair(response: httpx2.Response) -> TokenPairResponse:
    expect(response, 200)
    return TokenPairResponse.model_validate(response.json())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()

    username = f"check8-{uuid4().hex[:12]}"
    credentials = {"username": username, "password": uuid4().hex}
    expect(post("register", credentials), 201)
    laptop = pair(post("login", credentials))
    phone = pair(post("login", credentials))

    if args.restart:
        input("Restart the API in the other terminal, then press Enter: ")

    barrier = Barrier(2)

    def competing_refresh() -> httpx2.Response:
        barrier.wait(timeout=10)
        return refresh(laptop.refresh_token)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(competing_refresh) for _ in range(2)]
        results = [future.result() for future in futures]

    statuses = sorted(response.status_code for response in results)
    if statuses != [200, 401]:
        raise RuntimeError(f"Expected one winner and one rejection, got {statuses}.")

    winner = pair(next(response for response in results if response.status_code == 200))
    expect(refresh(winner.refresh_token), 401)
    print("PASS: one rotation succeeded; replay revoked its successor.")

    phone_successor = pair(refresh(phone.refresh_token))
    print("PASS: the independent login can still refresh.")

    logout_body = {"refresh_token": phone_successor.refresh_token}
    expect(post("logout", logout_body), 204)
    expect(refresh(phone_successor.refresh_token), 401)
    print("PASS: logout revoked the independent family.")
    print(f"Database check username: {username}")


if __name__ == "__main__":
    main()
