# STUDENT CONTEXT: S2-S6 | provided complete, like the files in data/: it is the source of the stream
# TO PREPARE / ADAPT: Kafka started; KAFKA_BOOTSTRAP_SERVERS = 127.0.0.1:9092 (laptop) or kafka:9092.
# EXPECTED CHECK: --count 30 sends 30 messages; the stream counts 24 accepted, 3 rejected, 3 duplicates.
#
"""Sensor simulator: publishes fictitious measurements to the Kafka topic.

    python -m app.simulator                          continuously (Compose, Kubernetes)
    python -m app.simulator --count 30 --interval 1  30 messages, then stops (S2, proofs)

Each message is a JSON object holding one measurement of one room, with the
same fields as the CSV columns:

    {"room": "A101", "measured_at": "2026-11-16T10:00:00+00:00",
     "co2_ppm": 712, "temperature_c": 20.8, "humidity_pct": 46.3}

The message key is the room: Kafka puts all the measurements of a room in the
same partition, so they are read in the order they were sent.

To exercise the quality checks, anomalies are sent on purpose, always at the
same positions. In each block of 10 messages, the 5th is invalid and the 10th
is an exact copy of the 9th (a duplicate, like a sensor sending again).
30 messages therefore give 24 valid measurements, 3 invalid messages and 3 duplicates.
"""
import argparse
import json
import logging
import os
import random
import signal
import time
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

from confluent_kafka import Producer

ROOMS = ["A101", "A102", "B201"]
log = logging.getLogger("simulator")


def _reading(room: str, measured_at: datetime, rng: random.Random, **changes) -> bytes:
    """One measurement as JSON; changes replaces a field to create an anomaly."""
    values = {
        "room": room,
        "measured_at": measured_at.isoformat(),
        "co2_ppm": rng.randint(420, 1400),
        "temperature_c": round(rng.uniform(19, 24), 1),
        "humidity_pct": round(rng.uniform(35, 55), 1),
    }
    values.update(changes)
    return json.dumps(values).encode("utf-8")


# The three anomalies sent in turn (messages 5, 15, 25, then 35...),
# with the reason the consumer must record.
ANOMALIES = [
    ("Invalid co2_ppm", lambda room, at, rng: _reading(room, at, rng, co2_ppm=99999)),
    ("Invalid message", lambda room, at, rng: b"capteur en panne"),
    ("Invalid humidity_pct", lambda room, at, rng: _reading(room, at, rng, humidity_pct=140.0)),
]


def messages(start: datetime, interval: int, seed: int = 42) -> Iterator[tuple[int, str, bytes, str]]:
    """Endlessly produce the messages in sending order: (number, key, value, kind).

    Pure function (no network access): a test can check the first 30 messages.
    A "round" sends one measurement per room; measured_at moves forward by interval seconds per round.
    """
    rng = random.Random(seed)  # fixed seed: the same sequence of values at every run
    previous: tuple[str, bytes] = ("", b"")
    number = 0
    while True:
        number += 1
        tick, index = divmod(number - 1, len(ROOMS))
        room = ROOMS[index]
        measured_at = start + timedelta(seconds=tick * interval)
        if number % 10 == 0:
            key, value, kind = *previous, "duplicate"  # exact copy of the previous message
        elif number % 10 == 5:
            reason, build = ANOMALIES[(number // 10) % len(ANOMALIES)]
            key, value, kind = room, build(room, measured_at, rng), f"invalid ({reason})"
        else:
            key, value, kind = room, _reading(room, measured_at, rng), "valid"
        previous = (key, value)
        yield number, key, value, kind


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="CampusData sensor simulator")
    parser.add_argument("--count", type=int, default=0, help="number of messages (0 = endless)")
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.environ.get("SIMULATOR_INTERVAL_SECONDS", "10")),
        help="seconds between two rounds (one message per room and per round)",
    )
    args = parser.parse_args()
    interval = max(1, args.interval)  # at least 1 s: two rounds never share the same instant
    topic = os.environ.get("KAFKA_TOPIC", "campus.measurements")
    servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")

    # Kubernetes and Docker stop a container with SIGTERM: we finish cleanly.
    stopping: list[bool] = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))

    # The producer keeps the messages in memory and sends them in the background;
    # if Kafka is missing, it retries on its own for message.timeout.ms.
    producer = Producer({"bootstrap.servers": servers, "client.id": "campus-simulator"})
    failures: list[str] = []

    def delivered(error, message) -> None:
        # Called by producer.poll() or flush(): Kafka has confirmed (or refused) the message.
        if error is not None:
            failures.append(str(error))
            log.error("message not delivered: %s", error)

    # measured_at starts from the current time, to the second, in UTC.
    start = datetime.now(timezone.utc).replace(microsecond=0)
    log.info("sending to %s, topic %s, one round every %s s", servers, topic, interval)
    for number, key, value, kind in messages(start, interval):
        producer.produce(topic, key=key.encode("utf-8"), value=value, on_delivery=delivered)
        producer.poll(0)  # handle the confirmations already received, without waiting
        log.info("message %s -> %s: %s", number, key, kind)
        if number == args.count or stopping:
            break
        if number % len(ROOMS) == 0:
            time.sleep(interval)  # end of a round: wait for the next one
    # Wait until Kafka has confirmed every message held in memory.
    remaining = producer.flush(30)
    if remaining or failures:
        log.error("%s message(s) not confirmed, %s failure(s)", remaining, len(failures))
        return 1
    log.info("all messages confirmed by Kafka")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
