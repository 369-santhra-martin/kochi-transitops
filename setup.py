"""Worker-side modules for optional Beam SDK staging via --setup_file."""

from setuptools import setup

setup(
    name="kochi_transitops",
    version="0.7.0",
    packages=["agents", "pipelines", "backend"],
    py_modules=[
        "beam_pipeline",
        "stream_engine",
        "synthetic",
        "event_ingest",
        "investigator",
        "pipeline",
        "transit",
        "gemini",
    ],
)
