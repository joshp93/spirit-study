"""Driver name resolution."""

from __future__ import annotations

from spirit_study.contracts.driver import StudyDriver

DRIVER_NAMES = ("fake", "scripted", "langgraph", "crewai", "openhands", "temporal")


def available_drivers() -> list[str]:
    """Return every driver name, implemented or planned."""
    return list(DRIVER_NAMES)


def get_driver(name: str) -> StudyDriver:
    """Return a driver by name.

    Args:
        name: Driver name from :data:`DRIVER_NAMES`.

    Returns:
        A driver instance.

    Raises:
        KeyError: The name is not a known driver.
        NotImplementedError: The driver is planned but has no implementation yet.
    """
    if name == "fake":
        from spirit_study.drivers.fake import FakeDriver

        return FakeDriver()
    if name == "scripted":
        from spirit_study.drivers.scripted_driver.runner import ScriptedDriver

        return ScriptedDriver()
    if name in DRIVER_NAMES:
        raise NotImplementedError(f"driver {name!r} is not implemented yet")
    raise KeyError(
        f"unknown driver {name!r}; available: {', '.join(DRIVER_NAMES)}"
    )
