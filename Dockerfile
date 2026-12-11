FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .

ENV DB_PATH=/tmp/timer_notebook.db

EXPOSE 10000

CMD ["python", "server.py"]
