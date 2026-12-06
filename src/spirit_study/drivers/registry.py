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
    if name == "langgraph":
        from spirit_study.drivers.langgraph_driver import LangGraphDriver

        return LangGraphDriver()
    if name == "crewai":
        try:
            from spirit_study.drivers.crewai_driver import CrewAIDriver
        except ImportError as exc:
            raise NotImplementedError(
                "driver 'crewai' requires Python 3.13 and the crewai extra: "
                "UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13 "
                "--extra crewai ss run --driver crewai ..."
            ) from exc
        return CrewAIDriver()
    if name == "openhands":
        from spirit_study.drivers.openhands_driver import OpenHandsDriver

        return OpenHandsDriver()
    if name == "temporal":
        from spirit_study.drivers.temporal_driver import TemporalDriver

        return TemporalDriver()
    if name in DRIVER_NAMES:
        raise NotImplementedError(f"driver {name!r} is not implemented yet")
    raise KeyError(
        f"unknown driver {name!r}; available: {', '.join(DRIVER_NAMES)}"
    )
