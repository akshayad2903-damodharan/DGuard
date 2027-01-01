"""Streamlit launcher. Set native thread limits before importing the dashboard."""
import os

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

# Streamlit loads root Secrets into the environment before running this file.
# Keep explicit server overrides, including the synthetic-only public mode.
os.environ.setdefault("DGUARD_MODE", "public_interactive")

from dguard.dashboard.app import main

main()
