#!/bin/sh
# Run a research script on one low-priority thread so the live writer keeps the CPU.
cd "$(dirname "$0")" && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 exec nice -n 15 uv run python "$@"
