# Meshtastic Search Bot
# Copyright (C) 2026 Ylan Rousselle
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import time
import threading
from pubsub import pub # type: ignore[import-not-found]  # requires: pip install meshtastic
from meshtastic.tcp_interface import TCPInterface  # type: ignore[import-not-found]  # requires: pip install meshtastic
import os
from bot import answer_question

MESHTASTIC_HOST = os.getenv("MESHTASTIC_HOST")
MESHTASTIC_PORT = int(os.getenv("MESHTASTIC_PORT", "4403"))
SEARCH_CHANNEL_INDEX = int(os.getenv("CHANNEL_INDEX"))
SEARCH_CHANNEL_NAME = os.getenv("CHANNEL_NAME")
CITY = os.getenv("CITY", "Paris, France")
# Pause between two parts of an answer: the LoRa radio drops packets sent in a burst
SEND_DELAY_SECONDS = float(os.getenv("SEND_DELAY_SECONDS", "5"))

def get_sender_position(interface, packet):
    """Returns (lat, lon) of the sender node, or None if unknown."""
    try:
        node = interface.nodesByNum.get(packet.get("from"))
        position = (node or {}).get("position") or {}
        lat, lon = position.get("latitude"), position.get("longitude")
        if lat is not None and lon is not None:
            return (lat, lon)
    except Exception as e:
        print(f"[POS] Error reading position: {e}", flush=True)
    return None

def on_receive(packet, interface):
    print(f"\n\n\n[BOT] Call: on_receive")
    
    try:
        decoded = packet.get("decoded", {})
        # Only text messages
        if decoded.get("portnum") != "TEXT_MESSAGE_APP":
            return
        question = decoded.get("text")
        if not question:
            return
        # IMPORTANT:
        # We retrieve the actual channel of the received packet.
        received_channel = packet.get("channel", 0)
        print(
            f"[RX] channel={received_channel} "
            f"question={question}",
            flush=True
        )
        # We ONLY reply on channel 2 / search
        if received_channel != SEARCH_CHANNEL_INDEX:
            print(
                f"[RX] Ignored: channel {received_channel} "
                f"(expected {SEARCH_CHANNEL_INDEX})",
                flush=True
            )
            return
        
        sender = packet.get("fromId", "unknown")
        # ID of the message we are replying to
        original_packet_id = packet.get("id")

        print(
            f"[SEARCH] Question from {sender}: {question}",
            flush=True
        )

        position = get_sender_position(interface, packet)
        print(f"[POS] Position of {sender}: {position}", flush=True)

        answers = answer_question(question, position)

        for index, answer in enumerate(answers):
            if index > 0:
                time.sleep(SEND_DELAY_SECONDS)
            try:
                interface.sendText(
                    answer,
                    channelIndex=received_channel,
                    replyId=original_packet_id
                )
            except TypeError:
                # Older version of the lib without replyId: send without linking
                print("[TX] replyId not supported, sending without linked reply", flush=True)
                interface.sendText(
                    answer,
                    channelIndex=received_channel
                )

            print(
                f"[TX] Answer part sent on "
                f"channel={received_channel} ({SEARCH_CHANNEL_NAME}) "
                f"in reply to id {original_packet_id}",
                flush=True
            )
    except Exception as e:
        print(f"[BOT] Error: {e}", flush=True)

def on_connection(interface, topic=pub.AUTO_TOPIC):

    print(f"[BOT] Call: on_connection")

    print(
        f"[MESHTASTIC] Connected to "
        f"{MESHTASTIC_HOST}:{MESHTASTIC_PORT}",
        flush=True
    )

    print("[MESHTASTIC] Local channels:", flush=True)
    try:
        for index, channel in enumerate(interface.localNode.channels):
            print(
                f"  [{index}] {channel.settings.name}",
                flush=True
            )
    except Exception as e:
        print(
            f"[MESHTASTIC] Unable to read channels: {e}",
            flush=True
        )

connection_lost = threading.Event()

def on_connection_lost(interface, topic=pub.AUTO_TOPIC):
    print("[MESHTASTIC] Connection lost.", flush=True)
    connection_lost.set()

pub.subscribe(
    on_receive,
    "meshtastic.receive.text"
)
pub.subscribe(
    on_connection,
    "meshtastic.connection.established"
)
pub.subscribe(
    on_connection_lost,
    "meshtastic.connection.lost"
)

RECONNECT_DELAY_SECONDS = int(os.getenv("RECONNECT_DELAY_SECONDS", "10"))

def connect() -> TCPInterface:
    print(
        f"Connecting to {MESHTASTIC_HOST}:{MESHTASTIC_PORT}...",
        flush=True
    )
    connection_lost.clear()
    interface = TCPInterface(
        hostname=MESHTASTIC_HOST,
        portNumber=MESHTASTIC_PORT
    )
    print(
        f"Bot started — listening on "
        f"[{SEARCH_CHANNEL_INDEX}] {SEARCH_CHANNEL_NAME}\n"
        f"[CONFIG] City: {CITY}\n",
        flush=True
    )
    return interface

interface = connect()

try:
    while True:
        try:
            time.sleep(5)
            # The meshtastic interface closes its reading thread on a
            # network error (broken pipe, reset...) without raising here:
            # we therefore detect the disconnection via the pubsub callback.
            if connection_lost.is_set():
                raise ConnectionError("Meshtastic connection lost")
        except Exception as e:
            print(
                f"[MESHTASTIC] Connection lost ({e}), "
                f"reconnecting in {RECONNECT_DELAY_SECONDS}s...",
                flush=True
            )
            try:
                interface.close()
            except Exception:
                pass
            # Keep retrying while the connection fails: connect() clears the
            # connection_lost flag, so a plain new iteration would not retry.
            while True:
                time.sleep(RECONNECT_DELAY_SECONDS)
                try:
                    interface = connect()
                    break
                except Exception as reconnect_error:
                    print(
                        f"[MESHTASTIC] Reconnection failed: {reconnect_error}",
                        flush=True
                    )

except KeyboardInterrupt:
    print("Stopping the bot.", flush=True)
    interface.close()
