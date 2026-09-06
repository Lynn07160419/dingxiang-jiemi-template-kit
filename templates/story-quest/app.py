#!/usr/bin/env python3
"""Runnable entry point for the configurable story-quest template."""

import engine
from event_config import apply_event_config, load_event_config


EVENT_CONFIG, EVENT_CONFIG_PATH = load_event_config(engine.ROOT)
apply_event_config(engine, EVENT_CONFIG, EVENT_CONFIG_PATH)


def main():
    engine.main()


if __name__ == "__main__":
    main()

