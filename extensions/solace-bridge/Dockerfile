FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bridge.py .
RUN useradd --system --uid 10001 bridge
USER 10001
CMD ["python", "-u", "bridge.py"]
