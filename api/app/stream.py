"""Kafka stream consumer: checks each message and stores the measurement.

    python -m app.stream      runs continuously (S2 terminal 4, Compose, Kubernetes)

The stream measurements go to a dedicated dataset, created on the first message. The
stream is tracked there as a permanent upload named "kafka:<topic>", always succeeded:
its counters grow with each message, and the interface shows it like any other upload.
"""
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone

from confluent_kafka import Consumer, KafkaException, TopicPartition
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.ingestion import EXPECTED_HEADER, MAX_DETAILED_ERRORS, check_line
from app.models import Dataset, Ingestion, Measurement

TOPIC = os.environ.get("KAFKA_TOPIC", "campus.measurements")
DATASET_NAME = os.environ.get("STREAM_DATASET_NAME", "Sensor stream (Kafka)")
STREAM_FILENAME = f"kafka:{TOPIC}"
RETRY_SECONDS = 5

log = logging.getLogger("stream")


def parse_message(raw: bytes | None, now: datetime) -> dict:
    """Check a message. Returns the measurement, or raises ValueError with the reason."""
    # TODO: this naive decoding does not follow the contract. A text that is not JSON
    #       gives an unreadable reason, and a JSON object without the 5 fields crashes
    #       the consumer (KeyError). The contract requires ValueError("Invalid message") if:
    #       - raw is not JSON (json.loads raises ValueError, or TypeError if raw is None);
    #       - the JSON is not an object (dict);
    #       - its keys are not exactly those of EXPECTED_HEADER.
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):  # empty message, non-UTF-8 bytes, text that is not JSON
        raise ValueError("Invalid message") from None
    if not isinstance(data, dict) or set(data) != set(EXPECTED_HEADER):
        raise ValueError("Invalid message")
    # Rules 2 to 7 are those of a CSV line: we reuse check_line.
    return check_line([str(data[key]) for key in EXPECTED_HEADER], now)


def stream_ingestion(session: Session) -> Ingestion:
    """Find, or create on the first message, the stream dataset and its permanent upload."""
    query = select(Dataset).where(Dataset.name == DATASET_NAME).with_for_update()
    dataset = session.scalars(query).first()
    if dataset is None:
        # ON CONFLICT: if another consumer has just created the dataset, we keep it.
        session.execute(
            insert(Dataset)
            .values(name=DATASET_NAME, owner="Sensors", description=f"Measurements received from topic {TOPIC}")
            .on_conflict_do_nothing(index_elements=["name"])
        )
        dataset = session.scalars(query).one()
    ingestion = session.scalars(
        select(Ingestion).where(Ingestion.dataset_id == dataset.id, Ingestion.filename == STREAM_FILENAME)
    ).first()
    if ingestion is None:
        now = datetime.now(timezone.utc)
        ingestion = Ingestion(
            dataset_id=dataset.id,
            filename=STREAM_FILENAME,
            content=b"",  # no file: the measurements arrive one by one
            status="succeeded",  # never pending: the worker and the retry ignore it
            rows_total=0,
            rows_accepted=0,
            rows_rejected=0,
            rows_duplicate=0,
            errors=[],
            started_at=now,
        )
        session.add(ingestion)
        session.flush()  # get ingestion.id before inserting the measurement
    return ingestion


def handle(raw: bytes | None, now: datetime | None = None) -> str:
    """Process a message in ONE transaction. Returns accepted, duplicate or the rejection reason."""
    now = now or datetime.now(timezone.utc)
    with SessionLocal() as session:
        ingestion = stream_ingestion(session)
        ingestion.rows_total += 1
        try:
            row = parse_message(raw, now)
        except ValueError as error:
            outcome = str(error)
            ingestion.rows_rejected += 1
            if len(ingestion.errors) < MAX_DETAILED_ERRORS:
                # For the stream, "line" is the number of the received message (1, 2, 3...).
                ingestion.errors = [*ingestion.errors, {"line": ingestion.rows_total, "reason": outcome}]
        else:
            # Same UNIQUE constraint as for files: a message received twice
            # (sensor duplicate or Kafka re-read) is never inserted twice.
            inserted = session.execute(
                insert(Measurement)
                .values(**row, dataset_id=ingestion.dataset_id, ingestion_id=ingestion.id)
                .on_conflict_do_nothing(index_elements=["dataset_id", "room", "measured_at"])
                .returning(Measurement.id)
            ).first()
        
            if inserted is None:
                outcome = "duplicate"
                ingestion.rows_duplicate += 1
            else:
                outcome = "accepted"
                ingestion.rows_accepted += 1
        ingestion.finished_at = datetime.now(timezone.utc)  # time of the last processed message
        session.commit()  # measurement and counters committed together
    return outcome


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")
    consumer = Consumer(
        {
            "bootstrap.servers": servers,
            # The consumers of a same group share the topic's partitions, and Kafka
            # remembers for this group the position (offset) of the last committed message.
            "group.id": os.environ.get("KAFKA_GROUP_ID", "campus-stream"),
            # First start of the group: read the topic from the beginning.
            "auto.offset.reset": "earliest",
            # We commit the offset ourselves, AFTER the SQL COMMIT (see below).
            "enable.auto.commit": False,
            # Create the topic if it does not exist yet (consumer started before the simulator).
            "allow.auto.create.topics": True,
        }
    )
    consumer.subscribe([TOPIC])
    stopping: list[bool] = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))
    log.info("reading topic %s on %s", TOPIC, servers)
    try:
        while not stopping:
            message = consumer.poll(1.0)  # wait at most 1 s for a message
            if message is None:
                continue
            if message.error():
                # Kafka missing, topic being created...: the client retries on its own.
                log.warning("kafka: %s", message.error())
                continue
            try:
                outcome = handle(message.value())
            except (OperationalError, ProgrammingError):
                # Database unavailable or tables missing: we do not commit the offset and we
                # seek back to this message to re-read it on the next attempt. Nothing is lost.
                log.error("database unavailable, message re-read in %s s", RETRY_SECONDS)
                consumer.seek(TopicPartition(message.topic(), message.partition(), message.offset()))
                time.sleep(RETRY_SECONDS)
                continue
            # Commit the offset only now: after a crash between the two COMMITs, the
            # message is re-read on restart and counted as a duplicate (at least once).
            try:
                consumer.commit(message=message, asynchronous=False)
            except KafkaException as error:
                # Kafka down at this instant: the position will be committed with the next message.
                log.warning("offset not committed (%s)", error)
            log.info(
                "message partition %s offset %s: %s", message.partition(), message.offset(), outcome
            )
    except KeyboardInterrupt:
        pass  # Ctrl+C in the terminal
    finally:
        consumer.close()  # leave the group cleanly: the partitions are reassigned
    return 0


if __name__ == "__main__":
    raise SystemExit(main())