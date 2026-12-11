FROM python:3.11-slim

WORKDIR /app

RUN mkdir -p /data && chmod 777 /data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .

ENV PORT=7860
ENV DB_PATH=/data/timer_notebook.db

EXPOSE 7860

CMD ["python", "server.py"]
