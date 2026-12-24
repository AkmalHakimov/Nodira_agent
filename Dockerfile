FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY nodira/*.py ./nodira/
COPY demo.py live.py bot.py test_*.py ./
CMD ["python", "bot.py"]
