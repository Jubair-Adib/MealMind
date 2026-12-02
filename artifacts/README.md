# Artifacts

Locally produced model files (`models/`) and evaluation reports (`reports/`).
Binary/large files are gitignored. Only load joblib artifacts that were produced
locally by this project's training code (joblib/pickle can execute code).
Each model artifact must be accompanied by a version, training-data description,
seed and metrics file. None exist yet.
