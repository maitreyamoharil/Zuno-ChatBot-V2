STEPS:
python -m venv .venv
.venv\Scripts\Activate
pip install -r requirements.txt
uvicorn app:app --reload
deactivate