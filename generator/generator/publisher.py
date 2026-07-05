"""MQTT publisher with QoS 1 and exponential-backoff reconnect."""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

logger = logging.getLogger(__name__)

TOPIC_TEMPLATE = "telemetry/{drone_id}"
RECONNECT_DELAYS = [1, 2, 4, 8, 16, 30]


class MQTTPublisher:
    def __init__(self, host: str, port: int = 1883):
        self.host = host
        self.port = port
        self._client = mqtt.Client(client_id="generator", protocol=mqtt.MQTTv311)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._connected = False

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected = True
            logger.info("MQTT connected to %s:%s", self.host, self.port)
        else:
            logger.error("MQTT connect failed, rc=%s", rc)

    def _on_disconnect(self, client, userdata, rc):
        self._connected = False
        logger.warning("MQTT disconnected, rc=%s", rc)

    def connect(self):
        for delay in RECONNECT_DELAYS:
            try:
                self._client.connect(self.host, self.port, keepalive=60)
                self._client.loop_start()
                timeout = 5.0
                start = time.monotonic()
                while not self._connected and (time.monotonic() - start) < timeout:
                    time.sleep(0.1)
                if self._connected:
                    return
            except Exception as exc:
                logger.warning("MQTT connect attempt failed (%s), retrying in %ds", exc, delay)
                time.sleep(delay)
        raise RuntimeError(f"Could not connect to MQTT broker at {self.host}:{self.port}")

    def publish(self, event: dict) -> None:
        drone_id = event.get("drone_id", "unknown")
        topic = TOPIC_TEMPLATE.format(drone_id=drone_id)
        payload = json.dumps(event, default=str)
        result = self._client.publish(topic, payload, qos=1)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            logger.warning("Publish failed for %s: rc=%s", drone_id, result.rc)

    def disconnect(self):
        self._client.loop_stop()
        self._client.disconnect()
