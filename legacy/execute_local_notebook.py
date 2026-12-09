import os, sys, json
from pathlib import Path
import nbformat
from nbconvert.preprocessors import ExecutePreprocessor

nb_in = Path("2-Tekrek-M2-Dasar-Statistik-FIKTI-FTI (Informatika, Teknik Elektro).ipynb")
nb_out = Path("executed_local_master.ipynb")

print("Reading master notebook...", flush=True)
with open(nb_in, "r", encoding="utf-8") as f:
    nb = nbformat.read(f, as_version=4)

ep = ExecutePreprocessor(timeout=600, kernel_name="python3")
print("Executing all 38 cells in local Python kernel...", flush=True)
ep.preprocess(nb, {"metadata": {"path": "."}})

print("Saving executed notebook...", flush=True)
with open(nb_out, "w", encoding="utf-8") as f:
    nbformat.write(nb, f)

print(f"Done! Executed notebook saved to {nb_out.resolve()}", flush=True)
