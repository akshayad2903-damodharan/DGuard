"""Streamlit launcher. Set native thread limits before importing the dashboard."""
import os

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

from dguard.dashboard.app import main

main()
